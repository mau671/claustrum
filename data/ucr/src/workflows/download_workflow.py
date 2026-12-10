"""Stateless download layer for the UCR sources.

All downloads go to a caller-provided temporary directory. Nothing is
merged with a previous run; ``data/ucr/data`` only receives the final
snapshot and publish state, mirroring the ITCR pipeline.
"""

from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from src.domains.offering.models import GuideOutcome
from src.domains.offering.models import OfferingDownloadReport
from src.domains.registry import Registry
from src.domains.study_plan.alt_sources import ALT_SOURCES
from src.domains.registry import TermKey
from src.domains.registry import parse_calendario_events
from src.infra.pdf import extract_page_texts
from src.infra.ucr_api.endpoints.calendario import CalendarioClient
from src.infra.ucr_api.endpoints.cea import CeaClient
from src.infra.ucr_api.endpoints.cortes import CortesClient
from src.infra.ucr_api.endpoints.guia import GuiaHistoricaClient

DEFAULT_CONCURRENCY = 4


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")


def download_registry(raw_dir: Path, year: int) -> None:
    """Download Cortes, the CEA page, the GGH index and the calendar."""
    cortes_client = CortesClient()
    cortes = cortes_client.fetch_all(year, raw_dir / "cortes")
    _write_json(raw_dir / "cortes" / "cortes.json", cortes)
    complete = all(entry.get("complete") for entry in cortes["per_recinto"].values())
    print(
        f"[registry] cortes year={year} complete={complete} "
        f"recintos={len(cortes['per_recinto'])} "
        f"carreras={sum(len(e.get('rows') or []) for e in cortes['per_recinto'].values())}",
        flush=True,
    )

    cea_client = CeaClient()
    try:
        rows = cea_client.fetch_rows()
        cea_complete = bool(rows)
        cea_error = None
    except Exception as exc:  # noqa: BLE001 - recorded in the coverage manifest
        rows = []
        cea_complete = False
        cea_error = repr(exc)
    finally:
        cea_client.close()
    _write_json(
        raw_dir / "cea" / "cea.json",
        {"rows": rows, "complete": cea_complete, "error": cea_error},
    )
    print(f"[registry] cea rows={len(rows)} complete={cea_complete}", flush=True)

    guia_client = GuiaHistoricaClient()
    try:
        index = guia_client.probe_index()
    except Exception as exc:  # noqa: BLE001 - recorded; guides become errors
        index = {"entries": [], "ciclos_por_anio": {}, "error": repr(exc)}
    finally:
        guia_client.close()
    _write_json(raw_dir / "guia" / "guia_index.json", index)
    print(
        f"[registry] ggh index entries={len(index.get('entries') or [])} "
        f"ciclos={index.get('ciclos_por_anio')}",
        flush=True,
    )

    calendario_client = CalendarioClient()
    try:
        record = calendario_client.download(
            year, raw_dir / "calendario" / f"calendario_{year}.pdf"
        )
    finally:
        calendario_client.close()
    events: dict[str, Any] = {}
    if record.get("is_pdf") and record.get("path"):
        try:
            page_texts = extract_page_texts(Path(record["path"]))
            parsed = parse_calendario_events(page_texts)
            events = {
                f"{modality}|{period}": rows
                for (modality, period), rows in sorted(parsed.items())
            }
        except Exception as exc:  # noqa: BLE001 - calendar events are best-effort
            record["parse_error"] = repr(exc)
    _write_json(
        raw_dir / "calendario" / "calendario.json",
        {"year": year, "record": record, "events": events},
    )
    print(f"[registry] calendario is_pdf={record.get('is_pdf')} events={len(events)}", flush=True)


def download_study_plans(
    raw_dir: Path,
    registry: Registry,
    concurrency: int = DEFAULT_CONCURRENCY,
) -> None:
    """Download every CEA plan PDF (deduplicated by URL)."""
    cea_payload = json.loads((raw_dir / "cea" / "cea.json").read_text(encoding="utf-8"))
    urls: list[str] = []
    seen: set[str] = set()
    for row in cea_payload.get("rows") or []:
        for url in row.get("pdf_urls") or []:
            if url not in seen:
                seen.add(url)
                urls.append(url)
    print(f"[study_plan] unique pdf urls={len(urls)}", flush=True)

    dest_dir = raw_dir / "cea" / "planes"
    dest_dir.mkdir(parents=True, exist_ok=True)
    manifest: dict[str, Any] = {}

    def fetch(idx_url: tuple[int, str]) -> tuple[str, dict[str, Any]]:
        idx, url = idx_url
        client = CeaClient()
        try:
            dest = dest_dir / f"plan_{idx:03d}.pdf"
            return url, client.download_plan_pdf(url, dest)
        finally:
            client.close()

    with ThreadPoolExecutor(max_workers=max(concurrency, 1)) as executor:
        for url, record in executor.map(fetch, enumerate(sorted(urls))):
            manifest[url] = record

    # URL variants: some CEA links point at ``<codigo>-<plan>_rotated.pdf``
    # files that do not exist (404) while the unrotated twin does (measured:
    # 600503-2_rotated.pdf -> 404, 600503-2.pdf -> 200 complete PDF). Retry
    # failed downloads with each generated variant; a successful variant is
    # recorded under the original CEA URL with ``variant_url`` set.
    variant_recovered = 0
    failed = [url for url, record in manifest.items() if not record.get("is_pdf")]
    for position, url in enumerate(failed):
        for variant in url_variants(url):
            if variant == url:
                continue
            client = CeaClient()
            try:
                dest = dest_dir / f"plan_variant_{len(manifest) + position:03d}.pdf"
                record = client.download_plan_pdf(variant, dest)
            finally:
                client.close()
            if record.get("is_pdf"):
                record = {**record, "variant_url": variant, "requested_url": url}
                manifest[url] = record
                variant_recovered += 1
                print(f"[study_plan] variant recovered: {url} -> {variant}", flush=True)
                break

    ok = sum(1 for record in manifest.values() if record.get("is_pdf"))
    _write_json(raw_dir / "cea" / "planes_manifest.json", manifest)
    print(
        f"[study_plan] downloaded pdf={ok}/{len(manifest)} "
        f"variant_recovered={variant_recovered}",
        flush=True,
    )


def url_variants(url: str) -> list[str]:
    """Deterministic CEA URL variants for a failed plan download.

    Measured shapes: strip the ``_rotated`` suffix before ``.pdf`` (the
    600503-2 case). Query strings are preserved.
    """
    variants: list[str] = []
    if "_rotated.pdf" in url:
        variants.append(url.replace("_rotated.pdf", ".pdf", 1))
    return variants


def download_plan_fallbacks(
    raw_dir: Path,
    external_plan_ids: list[str] | None = None,
    concurrency: int = DEFAULT_CONCURRENCY,
) -> dict[str, Any]:
    """Download external alternative PDFs from the alt-source registry.

    Only plans listed in ``ALT_SOURCES`` (optionally restricted to
    ``external_plan_ids``) are fetched, into ``raw_dir/alt/``. Returns (and
    persists) ``{externalPlanId: [{label, url, path, is_pdf}]}``. The
    catalog processor tries an alternative only when the CEA draw stayed
    incomplete (CEA texto -> CEA OCR -> alternativa texto -> OCR alt).
    """
    requested = (
        sorted(set(external_plan_ids))
        if external_plan_ids is not None
        else sorted(ALT_SOURCES)
    )
    tasks: list[tuple[str, dict[str, Any]]] = []
    for external_id in requested:
        for candidate in ALT_SOURCES.get(external_id) or []:
            tasks.append((external_id, candidate))
    manifest: dict[str, Any] = {external_id: [] for external_id in requested}

    dest_dir = raw_dir / "alt"
    dest_dir.mkdir(parents=True, exist_ok=True)

    def fetch(task: tuple[int, str, dict[str, Any]]) -> tuple[str, dict[str, Any]]:
        idx, external_id, candidate = task
        client = CeaClient()
        try:
            dest = dest_dir / f"alt_{idx:03d}.pdf"
            record = client.download_plan_pdf(candidate["url"], dest)
        finally:
            client.close()
        return external_id, {
            "label": candidate.get("label", ""),
            "url": candidate["url"],
            "path": record.get("path"),
            "is_pdf": bool(record.get("is_pdf")),
            "status": record.get("status"),
        }

    indexed = [
        (idx, external_id, candidate)
        for idx, (external_id, candidate) in enumerate(tasks)
    ]
    with ThreadPoolExecutor(max_workers=max(concurrency, 1)) as executor:
        for external_id, record in executor.map(fetch, indexed):
            manifest.setdefault(external_id, []).append(record)
    _write_json(raw_dir / "alt" / "alt_manifest.json", manifest)
    ok = sum(
        1
        for records in manifest.values()
        for record in records
        if record.get("is_pdf")
    )
    print(f"[study_plan] alt downloads ok={ok}/{len(tasks)}", flush=True)
    return manifest


def _term_for_ciclo(year: int, ciclo: int) -> TermKey:
    if ciclo == 3:
        return TermKey(year=year, modality="VERANO", period=1)
    return TermKey(year=year, modality="SEMESTRE", period=ciclo)


def download_offerings(
    raw_dir: Path,
    registry: Registry,
    year: int,
    concurrency: int = DEFAULT_CONCURRENCY,
) -> OfferingDownloadReport:
    """Download GGH historicas guides (tipo 1_1) for the requested year."""
    index_path = raw_dir / "guia" / "guia_index.json"
    index = json.loads(index_path.read_text(encoding="utf-8")) if index_path.exists() else {}
    entries = [
        entry
        for entry in (index.get("entries") or [])
        if entry.get("year") == year and entry.get("ciclo") in (1, 2, 3)
    ]
    report = OfferingDownloadReport(
        year=year,
        ciclos_detected=sorted({int(entry["ciclo"]) for entry in entries}),
    )
    guide_dir = raw_dir / "guia" / str(year)
    guide_dir.mkdir(parents=True, exist_ok=True)
    print(
        f"[offering] ggh guides year={year} entries={len(entries)} "
        f"ciclos={report.ciclos_detected}",
        flush=True,
    )

    def fetch(entry: dict[str, Any]) -> GuideOutcome:
        term = _term_for_ciclo(year, int(entry["ciclo"]))
        campus = str(entry["recinto"])
        dest = guide_dir / f"{campus}_{term.modality}_{term.period}.pdf"
        client = GuiaHistoricaClient()
        try:
            record = client.download_guide(
                campus, int(entry["ciclo"]), year, dest
            )
        finally:
            client.close()
        status = "downloaded" if record.get("is_pdf") else "error"
        if not record.get("is_pdf"):
            print(
                f"[offering] guide {campus}/ciclo={entry['ciclo']} failed: "
                f"{record.get('error')}",
                flush=True,
            )
        return GuideOutcome(term=term, campus=campus, status=status)

    with ThreadPoolExecutor(max_workers=max(concurrency, 1)) as executor:
        for outcome in executor.map(fetch, entries):
            report.guides.append(outcome)

    ok = sum(1 for outcome in report.guides if outcome.complete)
    print(f"[offering] guides downloaded={ok}/{len(report.guides)}", flush=True)
    gaps = [outcome for outcome in report.guides if not outcome.complete]
    if gaps:
        print(
            f"[offering] WARNING: {len(gaps)} guide downloads failed; their "
            "scopes are recorded as incomplete coverage.",
            flush=True,
        )
    return report
