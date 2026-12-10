"""Stateless download layer for the UTN sources.

All downloads go to a caller-provided temporary directory. Phases:

1. ``download_registry``: degree fichas (matriz + plan URLs) and the
   institutional calendar candidates (best effort).
2. ``download_study_plans``: every unique plan PDF (NFC-normalised URLs).
3. ``download_offerings``: the guide index from Drive, its ``/Annots``
   campus PDFs, parsed into per-campus row JSON files.
"""

from __future__ import annotations

import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from src.domains.offering.guia_parser import parse_guia_pdf
from src.domains.offering.models import GuiaCampusOutcome
from src.domains.offering.models import GuiaDownloadReport
from src.infra.utn_site.client import UtnSiteClient
from src.infra.utn_site.client import drive_file_id
from src.infra.utn_site.discovery import calendario_candidates
from src.infra.utn_site.discovery import discover_fichas
from src.infra.utn_site.discovery import discover_guia_index_file_id
from src.infra.utn_site.discovery import normalize_plan_url
from src.infra.utn_site.pdf import annot_uris
from src.infra.utn_site.pdf import pdf_lines
from src.infra.utn_site.pdf import pdf_page_count

DEFAULT_CONCURRENCY = 4
_CALENDAR_MARKER = "CALENDARIO INSTITUCIONAL"


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8"
    )


def download_registry(raw_dir: Path) -> None:
    """Download degree fichas and calendar candidates."""
    client = UtnSiteClient()
    try:
        print("[registry] discovering degree fichas", flush=True)
        fichas = discover_fichas(client)
        _write_json(raw_dir / "carreras" / "fichas.json", fichas)
        with_pdfs = sum(1 for ficha in fichas if ficha.get("plan_urls"))
        print(
            f"[registry] fichas={len(fichas)} with_plan_pdfs={with_pdfs}",
            flush=True,
        )
        _download_calendar(client, raw_dir)
    finally:
        client.close()


def _download_calendar(client: UtnSiteClient, raw_dir: Path) -> None:
    """Best-effort calendar PDFs; failures only leave events empty."""
    manifest: list[dict[str, Any]] = []
    candidates: list[str] = []
    try:
        candidates = calendario_candidates(client)
    except Exception:  # noqa: BLE001 - calendar events are best effort
        candidates = []
    saved = 0
    for url in candidates[:8]:
        dest = raw_dir / "calendar" / f"calendario_{saved:02d}.pdf"
        try:
            file_id = drive_file_id(url)
            if file_id and "drive.google.com" in url:
                client.download_drive_file(file_id, dest)
            else:
                client.download_url(url, dest)
            text = "\n".join(pdf_lines(dest, max_pages=3)).upper()
            if _CALENDAR_MARKER not in text or "CUATRIMESTRE" not in text:
                dest.unlink(missing_ok=True)
                manifest.append({"url": url, "status": "not_calendar"})
                continue
        except Exception as exc:  # noqa: BLE001 - try the next candidate
            manifest.append(
                {"url": url, "status": "error", "error": f"{type(exc).__name__}: {exc}"}
            )
            continue
        manifest.append({"url": url, "status": "saved", "path": str(dest.relative_to(raw_dir))})
        saved += 1
    _write_json(raw_dir / "calendar" / "manifest.json", manifest)
    print(f"[registry] calendar pdfs saved={saved}", flush=True)


def _plan_download_jobs(raw_dir: Path) -> list[dict[str, Any]]:
    fichas_path = raw_dir / "carreras" / "fichas.json"
    fichas = json.loads(fichas_path.read_text(encoding="utf-8")) if fichas_path.exists() else []
    by_key: dict[str, dict[str, Any]] = {}
    for ficha in fichas if isinstance(fichas, list) else []:
        if not isinstance(ficha, dict):
            continue
        for plan_url in ficha.get("plan_urls", []) or []:
            # Identity is the NFC-normalised URL; the download uses the
            # first-seen original href (the server keeps some files in NFD).
            key = normalize_plan_url(str(plan_url)) or str(plan_url)
            job = by_key.setdefault(
                key,
                {
                    "url": key,
                    "download_url": str(plan_url),
                    "digest": hashlib.sha256(key.encode("utf-8")).hexdigest()[:16],
                    "ficha_urls": [],
                },
            )
            if str(ficha.get("url", "")) not in job["ficha_urls"]:
                job["ficha_urls"].append(str(ficha.get("url", "")))
    return [by_key[key] for key in sorted(by_key)]


def download_study_plans(
    raw_dir: Path,
    concurrency: int = DEFAULT_CONCURRENCY,
) -> list[dict[str, Any]]:
    """Download every unique study-plan PDF (NFC-normalised URLs)."""
    jobs = _plan_download_jobs(raw_dir)
    plans_dir = raw_dir / "plans"
    plans_dir.mkdir(parents=True, exist_ok=True)
    print(f"[catalog] plan pdfs={len(jobs)}", flush=True)

    def fetch(job: dict[str, Any]) -> dict[str, Any]:
        dest = plans_dir / f"{job['digest']}.pdf"
        rel = f"plans/{job['digest']}.pdf"
        client = UtnSiteClient()
        try:
            info = client.download_url(job["download_url"], dest)
            return {
                "url": job["url"],
                "download_url": job["download_url"],
                "path": rel,
                "status": "saved",
                "ficha_urls": job["ficha_urls"],
                **{key: info[key] for key in ("bytes", "md5") if key in info},
            }
        except Exception as exc:  # noqa: BLE001 - recorded per PDF
            return {
                "url": job["url"],
                "download_url": job["download_url"],
                "path": rel,
                "status": "error",
                "error": f"{type(exc).__name__}: {exc}",
                "ficha_urls": job["ficha_urls"],
            }
        finally:
            client.close()

    manifest: list[dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=max(concurrency, 1)) as executor:
        for index, result in enumerate(executor.map(fetch, jobs), start=1):
            manifest.append(result)
            if index % 20 == 0 or index == len(jobs):
                print(f"[catalog] plan pdfs {index}/{len(jobs)}", flush=True)
    manifest.sort(key=lambda item: str(item.get("path", "")))
    _write_json(plans_dir / "manifest.json", manifest)
    saved = sum(1 for item in manifest if item.get("status") == "saved")
    print(f"[catalog] plan pdfs saved={saved} errors={len(manifest) - saved}", flush=True)
    return manifest


def download_offerings(raw_dir: Path, year: int) -> GuiaDownloadReport:
    """Download and parse the current schedule guide (all campus PDFs)."""
    client = UtnSiteClient()
    report = GuiaDownloadReport(year=year)
    try:
        index_file_id, anchor_text = discover_guia_index_file_id(client)
        print(
            f"[offering] guia index anchor={anchor_text!r} file={index_file_id[:8]}...",
            flush=True,
        )
        index_dir = raw_dir / "guia_index"
        index_path = index_dir / "index.pdf"
        client.download_drive_file(index_file_id, index_path)
        uris = annot_uris(index_path)
        drive_ids: list[str] = []
        for uri in uris:
            file_id = drive_file_id(uri)
            if file_id and file_id != index_file_id and file_id not in drive_ids:
                drive_ids.append(file_id)
        if not drive_ids:
            msg = "Schedule guide index PDF has no Drive campus links in /Annots"
            raise RuntimeError(msg)
        print(f"[offering] guia campus links={len(drive_ids)}", flush=True)

        seen_campuses: set[str] = set()
        for file_id in drive_ids:
            tmp_path = raw_dir / "guia" / f"download_{file_id[:12]}.pdf"
            try:
                info = client.download_drive_file(file_id, tmp_path)
                parsed = parse_guia_pdf(tmp_path, filename=str(info.get("filename") or ""))
            except Exception as exc:  # noqa: BLE001 - per-campus isolation
                print(
                    f"[offering] guia download failed file={file_id[:8]}... "
                    f"{type(exc).__name__}: {exc}",
                    flush=True,
                )
                continue
            campus = str(parsed.get("campus") or "")
            if not campus or campus in seen_campuses:
                print(
                    f"[offering] guia skipped campus={campus or '?'} "
                    f"file={file_id[:8]}... duplicate_or_unknown",
                    flush=True,
                )
                continue
            seen_campuses.add(campus)
            pages = pdf_page_count(tmp_path)
            dest = raw_dir / "guia" / f"{campus}.pdf"
            tmp_path.replace(dest)
            rows = parsed.get("rows", [])
            report.outcomes.append(
                GuiaCampusOutcome(
                    campus=campus,
                    status="saved",
                    file=f"guia/{campus}.pdf",
                    md5=info.get("md5"),
                    rows=len(rows),
                    pages=pages,
                )
            )
            report.buffers += int(parsed.get("buffers") or 0)
            if report.guia_year is None:
                report.guia_year = parsed.get("year")
                report.guia_period = parsed.get("period")
            _write_json(
                raw_dir / "guia_rows" / f"{campus}.json",
                {
                    "campus": campus,
                    "year": parsed.get("year"),
                    "period": parsed.get("period"),
                    "md5": info.get("md5"),
                    "source_file_id": file_id,
                    "filename": info.get("filename"),
                    "pages": pages,
                    "rows": rows,
                },
            )
            print(
                f"[offering] guia campus={campus} pages={pages} rows={len(rows)}",
                flush=True,
            )
        if not report.outcomes:
            msg = "No schedule guide campus PDFs could be downloaded"
            raise RuntimeError(msg)
        print(
            f"[offering] guia period={report.guia_period} year={report.guia_year} "
            f"requested={year} match={report.matches_requested}",
            flush=True,
        )
        return report
    finally:
        client.close()
