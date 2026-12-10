"""Source-derived registry: campuses, academic units, modalities and terms.

Built exclusively from this run's downloads: WP posts/taxonomies (campus,
facultad -> escuela hierarchy and DSpace handles), Banner 9 terms for the
year and the Registro UNA calendar events. Nothing is read from a previous
run.
"""

from __future__ import annotations

import html
import json
import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from claustrum_publisher.text import normalize_text

from src.infra.una_api.endpoints.wp import clean_wp_title
from src.infra.una_api.endpoints.wp import extract_dspace_handle_ids

# Banner term-code suffix -> (modality, period), measured in spikes 05/18.
TERM_SUFFIX_MAP: dict[str, tuple[str, int]] = {
    "10": ("CICLO", 1),
    "20": ("CICLO", 2),
    "95": ("VERANO", 1),
    "05": ("TRIMESTRE", 1),
    "15": ("TRIMESTRE", 2),
    "25": ("TRIMESTRE", 3),
    "03": ("CUATRIMESTRE", 1),
    "13": ("CUATRIMESTRE", 2),
    "23": ("CUATRIMESTRE", 3),
    "00": ("ANUAL", 1),
}
TERM_SUFFIX_BY_KEY: dict[tuple[str, int], str] = {
    value: suffix for suffix, value in TERM_SUFFIX_MAP.items()
}

KNOWN_CAMPUS_CODES = {"HO", "HB", "BP", "CL", "CN", "BC", "HS", "SA"}

# Folded (accentless, uppercase) phrases -> Banner campus code. The WP
# "Sede Interuniversitaria" and Banner's SA campus (Alajuela) share SA.
_CAMPUS_PHRASES: tuple[tuple[str, str], ...] = (
    ("OMAR DENGO", "HO"),
    ("BENJAMIN NUNEZ", "HB"),
    ("PEREZ ZELEDON", "BP"),
    ("LIBERIA", "CL"),
    ("NICOYA", "CN"),
    ("COTO", "BC"),
    ("SARAPIQUI", "HS"),
    ("ALAJUELA", "SA"),
    ("INTERUNIVERSITARIA", "SA"),
)

MODALITY_DEFINITIONS: tuple[tuple[str, int], ...] = (
    ("CICLO", 2),
    ("TRIMESTRE", 3),
    ("CUATRIMESTRE", 3),
    ("ANUAL", 1),
    ("VERANO", 1),
)

_WHITESPACE_RE = re.compile(r"\s+")


def fold_text(value: Any) -> str:
    """Unescape, drop accents, uppercase and collapse whitespace."""
    text = html.unescape(str(value or ""))
    decomposed = unicodedata.normalize("NFD", text)
    folded = "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")
    return _WHITESPACE_RE.sub(" ", folded).strip().upper()


def resolve_campus_code(value: Any) -> str | None:
    """Map a campus name/description or Banner code to a registry code."""
    folded = fold_text(value)
    if folded in KNOWN_CAMPUS_CODES:
        return folded
    for phrase, code in _CAMPUS_PHRASES:
        if phrase in folded:
            return code
    return None


def term_key_from_banner_code(code: Any) -> TermKey | None:
    """Map a 6-digit Banner term code (``YYYY<suffix>``) to a TermKey."""
    text = str(code or "").strip()
    if len(text) != 6 or not text.isdigit():
        return None
    mapped = TERM_SUFFIX_MAP.get(text[4:6])
    if mapped is None:
        return None
    modality, period = mapped
    return TermKey(year=int(text[:4]), modality=modality, period=period)


@dataclass(frozen=True)
class TermKey:
    year: int
    modality: str
    period: int

    @property
    def external_key(self) -> str:
        return f"{self.year}_{self.modality}_{self.period}"

    def as_dict(self) -> dict[str, Any]:
        return {"year": self.year, "modality": self.modality, "period": self.period}


@dataclass
class CampusRecord:
    code: str
    name: str
    units: list[str] = field(default_factory=list)


@dataclass
class UnitRecord:
    code: str
    name: str
    campuses: list[str] = field(default_factory=list)


@dataclass
class ModalityRecord:
    code: str
    name: str
    periods: int


@dataclass
class TermRecord:
    key: TermKey
    events: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class Registry:
    year: int
    campuses: list[CampusRecord]
    units: list[UnitRecord]
    modalities: list[ModalityRecord]
    terms: list[TermRecord]
    banner_terms: dict[TermKey, str] = field(default_factory=dict)
    enrichment_term_code: str = ""
    post_associations: list[dict[str, Any]] = field(default_factory=list)
    wp_diagnostics: dict[str, Any] = field(default_factory=dict)
    faculties: list[UnitRecord] = field(default_factory=list)
    unit_faculty: dict[str, str] = field(default_factory=dict)

    def campus_codes(self) -> list[str]:
        return [campus.code for campus in self.campuses]

    def unit_codes(self) -> list[str]:
        return [unit.code for unit in self.units]

    def campus_by_name(self) -> dict[str, str]:
        """Map a source campus name to the campus code."""
        return {normalize_text(campus.name): campus.code for campus in self.campuses}

    def associations_for_handle(self, handle: str) -> list[dict[str, Any]]:
        return [
            assoc
            for assoc in self.post_associations
            if str(handle) in assoc.get("handles", [])
        ]


def _category_chain(
    term: dict[str, Any], by_id: dict[int, dict[str, Any]]
) -> list[dict[str, Any]]:
    chain: list[dict[str, Any]] = []
    current: dict[str, Any] | None = term
    seen: set[int] = set()
    while current is not None:
        term_id = current.get("id")
        if term_id in seen:
            break
        seen.add(term_id)
        chain.append(current)
        parent_id = current.get("parent") or 0
        current = by_id.get(parent_id) if parent_id else None
    return chain


def select_unit_term(
    category_ids: list[Any], by_id: dict[int, dict[str, Any]]
) -> dict[str, Any] | None:
    """Pick the deepest (escuela) category of a post, facultad excluded."""
    terms = [by_id[cid] for cid in category_ids if cid in by_id]
    if not terms:
        return None
    leaves = [
        term
        for term in terms
        if not any(
            other.get("id") != term.get("id")
            and term.get("id") in {a.get("id") for a in _category_chain(other, by_id)}
            for other in terms
        )
    ]
    pool = leaves or terms
    return sorted(
        pool,
        key=lambda t: (-len(_category_chain(t, by_id)), str(t.get("slug") or "")),
    )[0]


def _unit_code_for_term(
    term: dict[str, Any], by_id: dict[int, dict[str, Any]], taken: set[str]
) -> str:
    """Stable slug code; faculty slug prefix only on collision."""
    slug = str(term.get("slug") or "").strip().lower()
    if not slug:
        slug = f"unit-{term.get('id')}"
    if slug not in taken:
        return slug
    chain = _category_chain(term, by_id)
    parent_slug = str(chain[1].get("slug") or "").strip().lower() if len(chain) > 1 else ""
    code = f"{parent_slug}-{slug}" if parent_slug else f"{slug}-{term.get('id')}"
    suffix = 2
    while code in taken:
        code = f"{parent_slug}-{slug}-{suffix}" if parent_slug else f"{slug}-{suffix}"
        suffix += 1
    return code


def build_post_associations(
    posts: list[dict[str, Any]], taxonomies: dict[str, Any]
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Resolve each WP post to unit, campus codes, degrees and handles."""
    campus_by_id = {
        term.get("id"): term for term in taxonomies.get("campus", []) or []
    }
    grado_by_id = {
        term.get("id"): term for term in taxonomies.get("grado_academico", []) or []
    }
    category_by_id = {
        term.get("id"): term for term in taxonomies.get("categories", []) or []
    }
    associations: list[dict[str, Any]] = []
    diagnostics: dict[str, Any] = {
        "posts": len(posts),
        "posts_without_unit": 0,
        "posts_with_unmapped_campus": 0,
        "unmapped_campus_terms": [],
        "multi_leaf_posts": 0,
    }
    taken_codes: set[str] = set()
    term_codes: dict[Any, str] = {}
    for post in sorted(posts, key=lambda p: int(p.get("id") or 0)):
        category_ids = [cid for cid in post.get("categories") or []]
        unit_term = select_unit_term(category_ids, category_by_id)
        if unit_term is None:
            diagnostics["posts_without_unit"] += 1
            unit_code = ""
            unit_name = ""
            faculty_code = ""
            faculty_name = ""
        else:
            term_key_id = unit_term.get("id")
            if term_key_id not in term_codes:
                term_codes[term_key_id] = _unit_code_for_term(
                    unit_term, category_by_id, taken_codes
                )
                taken_codes.add(term_codes[term_key_id])
            unit_code = term_codes[term_key_id]
            unit_name = normalize_text(clean_wp_title(unit_term.get("name")))
            root_term = _category_chain(unit_term, category_by_id)[-1]
            root_key_id = root_term.get("id")
            if root_key_id not in term_codes:
                term_codes[root_key_id] = _unit_code_for_term(
                    root_term, category_by_id, taken_codes
                )
                taken_codes.add(term_codes[root_key_id])
            faculty_code = term_codes[root_key_id]
            faculty_name = normalize_text(clean_wp_title(root_term.get("name")))
        campus_codes: list[str] = []
        unmapped = False
        for campus_id in post.get("campus") or []:
            term = campus_by_id.get(campus_id)
            code = resolve_campus_code(term.get("name")) if term else None
            if code is None:
                unmapped = True
                name = clean_wp_title(term.get("name")) if term else str(campus_id)
                if name not in diagnostics["unmapped_campus_terms"]:
                    diagnostics["unmapped_campus_terms"].append(name)
            elif code not in campus_codes:
                campus_codes.append(code)
        if unmapped:
            diagnostics["posts_with_unmapped_campus"] += 1
        grados = [
            clean_wp_title(grado_by_id[gid].get("name"))
            for gid in post.get("grado_academico") or []
            if gid in grado_by_id
        ]
        content = (post.get("content") or {}).get("rendered", "")
        associations.append(
            {
                "post_id": int(post.get("id") or 0),
                "slug": str(post.get("slug") or ""),
                "title": clean_wp_title((post.get("title") or {}).get("rendered")),
                "unit_code": unit_code,
                "unit_name": unit_name,
                "faculty_code": faculty_code,
                "faculty_name": faculty_name,
                "campus_codes": sorted(campus_codes),
                "grados": grados,
                "handles": extract_dspace_handle_ids(content),
            }
        )
    return associations, diagnostics


def _read_json(path: Path) -> Any:
    if not path.exists():
        msg = f"Required source file not found: {path}"
        raise FileNotFoundError(msg)
    return json.loads(path.read_text(encoding="utf-8"))


def build_registry(
    raw_dir: Path, year: int, term_codes: list[str] | None = None
) -> Registry:
    """Build the registry from this run's WP, Banner 9 and calendar files."""
    posts = _read_json(raw_dir / "wp" / "posts.json")
    taxonomies = _read_json(raw_dir / "wp" / "taxonomies.json")
    if not isinstance(posts, list):
        posts = []
    if not isinstance(taxonomies, dict):
        taxonomies = {}
    associations, wp_diagnostics = build_post_associations(posts, taxonomies)

    campus_names: dict[str, str] = {}
    for term in taxonomies.get("campus", []) or []:
        if not isinstance(term, dict):
            continue
        code = resolve_campus_code(term.get("name"))
        if code and code not in campus_names:
            campus_names[code] = normalize_text(clean_wp_title(term.get("name")))

    unit_names: dict[str, str] = {}
    unit_campus_sets: dict[str, set[str]] = {}
    campus_unit_sets: dict[str, set[str]] = {}
    faculty_names: dict[str, str] = {}
    faculty_campus_sets: dict[str, set[str]] = {}
    unit_faculty: dict[str, str] = {}
    for assoc in associations:
        unit_code = assoc.get("unit_code") or ""
        if not unit_code:
            continue
        unit_names.setdefault(unit_code, assoc.get("unit_name") or unit_code)
        faculty_code = assoc.get("faculty_code") or ""
        if faculty_code:
            unit_faculty[unit_code] = faculty_code
            faculty_names.setdefault(
                faculty_code, assoc.get("faculty_name") or faculty_code
            )
        for campus_code in assoc.get("campus_codes", []):
            unit_campus_sets.setdefault(unit_code, set()).add(campus_code)
            campus_unit_sets.setdefault(campus_code, set()).add(unit_code)
            if faculty_code:
                faculty_campus_sets.setdefault(faculty_code, set()).add(campus_code)

    campuses = [
        CampusRecord(
            code=code,
            name=campus_names.get(code, code),
            units=sorted(campus_unit_sets.get(code, set())),
        )
        for code in sorted(campus_names)
    ]
    units = [
        UnitRecord(
            code=code,
            name=unit_names.get(code, code),
            campuses=sorted(unit_campus_sets.get(code, set())),
        )
        for code in sorted(unit_names)
    ]
    faculties = [
        UnitRecord(
            code=code,
            name=faculty_names.get(code, code),
            campuses=sorted(faculty_campus_sets.get(code, set())),
        )
        for code in sorted(faculty_names)
    ]
    modalities = [
        ModalityRecord(code=code, name=code, periods=periods)
        for code, periods in MODALITY_DEFINITIONS
    ]

    banner_payload = _read_json(raw_dir / "banner9" / "terms.json")
    raw_terms = banner_payload.get("terms", []) if isinstance(banner_payload, dict) else []
    allowed = {str(code) for code in term_codes} if term_codes else None
    banner_terms: dict[TermKey, str] = {}
    for item in raw_terms if isinstance(raw_terms, list) else []:
        if not isinstance(item, dict):
            continue
        code = str(item.get("code") or "")
        key = term_key_from_banner_code(code)
        if key is None or key.year != year:
            continue
        if allowed is not None and code not in allowed:
            continue
        banner_terms[key] = code

    events_by_term: dict[tuple[str, int], list[dict[str, Any]]] = {}
    calendar_path = raw_dir / "calendar" / "events.json"
    if calendar_path.exists():
        calendar_payload = json.loads(calendar_path.read_text(encoding="utf-8"))
        for event in calendar_payload.get("events", []) or []:
            if not isinstance(event, dict) or int(event.get("year") or 0) != year:
                continue
            key = (str(event.get("modality") or ""), int(event.get("period") or 0))
            events_by_term.setdefault(key, []).append(
                {
                    "label": str(event.get("label") or ""),
                    "value": str(event.get("value") or ""),
                }
            )
    terms = [
        TermRecord(
            key=key,
            events=sorted(
                events_by_term.get((key.modality, key.period), []),
                key=lambda e: e["label"],
            ),
        )
        for key in sorted(banner_terms, key=lambda k: (k.modality, k.period))
    ]
    ciclo_1 = TermKey(year=year, modality="CICLO", period=1)
    if ciclo_1 in banner_terms:
        enrichment_code = banner_terms[ciclo_1]
    elif banner_terms:
        enrichment_code = banner_terms[
            min(
                banner_terms,
                key=lambda k: (k.year, k.modality, k.period),
            )
        ]
    else:
        enrichment_code = f"{year}10"

    return Registry(
        year=year,
        campuses=campuses,
        units=units,
        modalities=modalities,
        terms=terms,
        banner_terms=banner_terms,
        enrichment_term_code=enrichment_code,
        post_associations=associations,
        wp_diagnostics=wp_diagnostics,
        faculties=faculties,
        unit_faculty=unit_faculty,
    )
