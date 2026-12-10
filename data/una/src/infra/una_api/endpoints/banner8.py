"""Banner 8 client (ssb.una.ac.cr/PROD): course detail and CRN detail.

Protocols measured in spikes 09 and 11:

- Course detail: ``bwckctlg.p_disp_course_detail?cat_term_in=<t>&
  subj_code_in=<MAT>&crse_numb_in=<NUM>`` (no login). Credits appear as
  ``4.000 Horas crédito``; prerequisites are an expression with ``y``/``o``
  and parentheses, e.g. ``EIF 200 ... y (MAY 220 ... o MAX 082 ...)``.
- CRN detail: ``bwckschd.p_disp_detail_sched?crn_in=<CRN>&term_in=<t>``
  carries real capacity (Capacidad/Real/Restante Lugares). Mean latency
  measured at 0,23 s per section (spike 09, n=25).

Requests keep a 0,2 s rhythm and bounded retries; callers count errors in
coverage/diagnostics and never abort the whole sync for one course or CRN.
"""

from __future__ import annotations

import html
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import requests
from bs4 import BeautifulSoup

BANNER8_BASE_URL = "https://ssb.una.ac.cr/PROD"
COURSE_DETAIL_PATH = "/bwckctlg.p_disp_course_detail"
CRN_DETAIL_PATH = "/bwckschd.p_disp_detail_sched"
REQUEST_DELAY_SECONDS = 0.2
MAX_ATTEMPTS = 3
RETRY_DELAYS = (1.0, 2.0)

_COURSE_CODE_RE = re.compile(r"\b([A-Z]{2,4})\s*-?\s*(\d{3,4}[A-Z]{0,2})\b")
_SPLIT_CODE_RE = re.compile(r"^([A-Z]{2,4})(\d{3,4})([A-Z]{0,2})$")
_CREDITS_RE = re.compile(r"([\d]+(?:\.\d+)?)\s*Horas cr[eé]dito", re.IGNORECASE)
_TITLE_RE = re.compile(r"^([A-Z]{2,4})\s+(\d{3,4}[A-Z]{0,2})\s*-\s*(.+)$", re.MULTILINE)
_LUGARES_RE = re.compile(r"Lugares[\s\S]{0,60}?(\d+)\s+(\d+)\s+(\d+)")
_DISJUNCTION_RE = re.compile(r"(\bo\b|\|)", re.IGNORECASE)


def _html_to_lines(html_text: str) -> list[str]:
    soup = BeautifulSoup(html_text or "", "html.parser")
    return [line.strip() for line in soup.get_text("\n", strip=True).splitlines()]


def split_course_code(code: Any) -> tuple[str, str, str]:
    """Split ``EIF401``/``QUY515L`` into ``(subject, digits, suffix)``."""
    text = str(code or "").strip().upper().replace(" ", "").replace("-", "")
    match = _SPLIT_CODE_RE.match(text)
    if not match:
        msg = f"Cannot split Banner course code: {code!r}"
        raise ValueError(msg)
    return match.group(1), match.group(2), match.group(3)


def normalize_course_code(value: Any) -> str:
    """Canonical course code from ``EIF 401``/``EIF-401`` style values."""
    match = _COURSE_CODE_RE.search(str(value or "").upper())
    if not match:
        return ""
    return f"{match.group(1)}{match.group(2)}"


def parse_course_detail_html(html_text: str) -> dict[str, Any]:
    """Parse a Banner 8 course-detail page (pure; fixture tested)."""
    lines = _html_to_lines(html_text)
    text = "\n".join(lines)
    credits: int | None = None
    credits_match = _CREDITS_RE.search(text)
    if credits_match:
        try:
            credits = int(round(float(credits_match.group(1))))
        except ValueError:
            credits = None
    name = ""
    title_match = _TITLE_RE.search(text)
    if title_match:
        name = html.unescape(title_match.group(3)).strip()
    prereq_text = ""
    for index, line in enumerate(lines):
        if line.lower().startswith("prerrequisitos"):
            block: list[str] = []
            inline = line.split(":", 1)[1].strip() if ":" in line else ""
            if inline:
                block.append(inline)
            for following in lines[index + 1 :]:
                if following.lower().startswith(
                    ("regresar", "nueva búsqueda", "nueva busqueda")
                ):
                    break
                block.append(following)
            prereq_text = " ".join(block).strip()
            break
    prereq_codes: list[str] = []
    seen: set[str] = set()
    for match in _COURSE_CODE_RE.finditer(prereq_text.upper()):
        code = f"{match.group(1)}{match.group(2)}"
        if code not in seen:
            seen.add(code)
            prereq_codes.append(code)
    # Faculty/division line: the "<Org> División" line right after the
    # "Tipos de Horario:" value (e.g. "Facult. de Exactas y Naturales
    # División", "Centro de Estudios Generales División").
    faculty = ""
    for index, line in enumerate(lines):
        if line.lower().startswith("tipos de horario"):
            for following in lines[index + 1 : index + 11]:
                if following.strip().lower().startswith("atributos"):
                    break
                folded = following.strip().upper()
                if folded.endswith("DIVISIÓN") or folded.endswith("DIVISION"):
                    faculty = following.strip().rsplit(None, 1)[0].strip()
                    break
            break
    return {
        "credits": credits,
        "name": name,
        "faculty": faculty,
        "prereq_codes": prereq_codes,
        "prereq_text": prereq_text,
        "has_disjunction": bool(prereq_codes and _DISJUNCTION_RE.search(prereq_text)),
    }


def parse_crn_detail_html(html_text: str) -> dict[str, Any]:
    """Parse a Banner 8 CRN-detail page for its real capacity (pure)."""
    text = "\n".join(_html_to_lines(html_text))
    match = _LUGARES_RE.search(text)
    if not match:
        return {"capacity": None, "enrolled": None, "seats_available": None}
    capacity, enrolled, seats = (int(group) for group in match.groups())
    return {
        "capacity": capacity,
        "enrolled": enrolled,
        "seats_available": seats,
    }


class Banner8Client:
    """Stateless Banner 8 fetcher with thread-local sessions.

    Course/CRN details are independent GETs, so bulk fetches run on a small
    thread pool; each worker keeps its own session and the 0,2 s rhythm.
    """

    def __init__(self) -> None:
        self._local = threading.local()

    def _session(self) -> requests.Session:
        session = getattr(self._local, "session", None)
        if session is None:
            session = requests.Session()
            session.headers.update({"User-Agent": "Mozilla/5.0 Chrome/130"})
            self._local.session = session
        return session

    def close(self) -> None:
        session = getattr(self._local, "session", None)
        if session is not None:
            session.close()
            self._local.session = None

    def _get_html(self, path: str, params: dict[str, Any]) -> str:
        last_error: Exception | None = None
        for attempt in range(MAX_ATTEMPTS):
            time.sleep(REQUEST_DELAY_SECONDS)
            try:
                response = self._session().get(
                    f"{BANNER8_BASE_URL}{path}", params=params, timeout=30
                )
                response.raise_for_status()
                return response.text
            except (requests.RequestException, ValueError) as exc:
                last_error = exc
                if attempt + 1 < MAX_ATTEMPTS:
                    time.sleep(RETRY_DELAYS[min(attempt, len(RETRY_DELAYS) - 1)])
        assert last_error is not None  # noqa: S101 - attempts >= 1
        raise last_error

    def _course_detail_page(
        self, subject: str, number: str, term_code: str
    ) -> dict[str, Any]:
        html_text = self._get_html(
            COURSE_DETAIL_PATH,
            {
                "cat_term_in": term_code,
                "subj_code_in": subject,
                "crse_numb_in": number,
            },
        )
        return parse_course_detail_html(html_text)

    @staticmethod
    def _detail_is_empty(detail: dict[str, Any]) -> bool:
        return (
            detail.get("credits") is None
            and not detail.get("name")
            and not detail.get("faculty")
        )

    def fetch_course_detail(
        self, code: str, term_code: str, fallback_term_code: str | None = None
    ) -> dict[str, Any]:
        subject, number, suffix = split_course_code(code)
        # Spike 11 queried digits only (QUY515L-style lab suffixes share the
        # theory page). Suffixed special courses (IDX010O, BIJ002OP) only
        # exist under their full number, so when the digits query returns
        # "No hay cursos" we retry with the full suffixed number, then at
        # the fallback term (courses offered only in CICLO II, e.g. ND*).
        parsed = self._course_detail_page(subject, number, term_code)
        if self._detail_is_empty(parsed) and suffix:
            retried = self._course_detail_page(
                subject, f"{number}{suffix}", term_code
            )
            if not self._detail_is_empty(retried):
                parsed = retried
        if (
            self._detail_is_empty(parsed)
            and fallback_term_code
            and fallback_term_code != term_code
        ):
            candidates = [number]
            if suffix:
                candidates.append(f"{number}{suffix}")
            for candidate_number in candidates:
                retried = self._course_detail_page(
                    subject, candidate_number, fallback_term_code
                )
                if not self._detail_is_empty(retried):
                    parsed = retried
                    break
        parsed["code"] = normalize_course_code(code)
        parsed["subject"] = subject
        parsed["number"] = number
        return parsed

    def fetch_crn_detail(self, crn: str, term_code: str) -> dict[str, Any]:
        html_text = self._get_html(
            CRN_DETAIL_PATH, {"crn_in": crn, "term_in": term_code}
        )
        parsed = parse_crn_detail_html(html_text)
        parsed["crn"] = str(crn)
        parsed["term"] = term_code
        return parsed

    def fetch_many_course_details(
        self,
        codes: list[str],
        term_code: str,
        *,
        workers: int = 4,
        fallback_term_code: str | None = None,
    ) -> tuple[dict[str, dict[str, Any]], dict[str, str]]:
        """Fetch many course details; returns ``(details, errors)``."""
        details: dict[str, dict[str, Any]] = {}
        errors: dict[str, str] = {}

        def fetch(code: str) -> tuple[str, dict[str, Any] | None, str | None]:
            try:
                return (
                    code,
                    self.fetch_course_detail(code, term_code, fallback_term_code),
                    None,
                )
            except Exception as exc:  # noqa: BLE001 - errors counted by caller
                return code, None, f"{type(exc).__name__}: {exc}"

        unique = sorted({code for code in codes if code})
        if workers <= 1 or len(unique) <= 1:
            results = [fetch(code) for code in unique]
        else:
            with ThreadPoolExecutor(max_workers=workers) as executor:
                results = list(executor.map(fetch, unique))
        for code, detail, error in results:
            if detail is not None:
                details[code] = detail
            elif error is not None:
                errors[code] = error
        return details, errors

    def fetch_many_crn_details(
        self, pairs: list[tuple[str, str]], *, workers: int = 4
    ) -> tuple[dict[tuple[str, str], int | None], dict[str, str]]:
        """Fetch capacities for ``(term_code, crn)`` pairs."""
        capacities: dict[tuple[str, str], int | None] = {}
        errors: dict[str, str] = {}

        def fetch(pair: tuple[str, str]) -> tuple[tuple[str, str], int | None, str | None]:
            term_code, crn = pair
            try:
                detail = self.fetch_crn_detail(crn, term_code)
                return pair, detail.get("capacity"), None
            except Exception as exc:  # noqa: BLE001 - errors counted by caller
                return pair, None, f"{type(exc).__name__}: {exc}"

        unique = sorted(set(pairs))
        if workers <= 1 or len(unique) <= 1:
            results = [fetch(pair) for pair in unique]
        else:
            with ThreadPoolExecutor(max_workers=workers) as executor:
                results = list(executor.map(fetch, unique))
        for pair, capacity, error in results:
            capacities[pair] = capacity
            if error is not None:
                errors[f"{pair[0]}:{pair[1]}"] = error
        return capacities, errors
