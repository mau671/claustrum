"""Banner 9 student SSB client (studentssb.una.ac.cr).

Exact public protocol measured in spikes 05/14/18:

1. ``GET /ssb/term/termSelection?mode=search`` -> session cookie plus the
   ``synchronizerToken`` meta, sent afterwards as ``X-Synchronizer-Token``.
2. ``GET /ssb/term/saveTerm?mode=search&term=<t>&uniqueSessionId=<uid>``.
3. ``POST /ssb/term/search?mode=search`` with ``term=<t>`` form fields.
4. ``GET /ssb/classSearch/classSearch`` (refreshes the token).
5. ``GET /ssb/searchResults/searchResults`` paginating with
   ``pageOffset``/``pageMaxSize=50`` inside the same session.

Critical spike finding: the search sticks to the first subject of the HTTP
session, so the term session (steps 1-4) must be re-established for every
(term, subject) pair before enumerating its sections.
"""

from __future__ import annotations

import json
import random
import re
import string
import time
from pathlib import Path
from typing import Any

import requests

BANNER9_BASE_URL = "https://studentssb.una.ac.cr/StudentRegistrationSsb"
PAGE_MAX_SIZE = 50
SUBJECT_PAGE_SIZE = 10
TERM_PAGE_SIZE = 100
SUBJECT_SLEEP_SECONDS = 0.1
PAGE_SLEEP_SECONDS = 0.1
MAX_SECTION_ATTEMPTS = 2

_TOKEN_RE = re.compile(r'name="synchronizerToken" content="([^"]+)"')


def _new_unique_session_id() -> str:
    suffix = "".join(random.choices(string.ascii_lowercase + string.digits, k=5))
    return f"{suffix}{int(time.time() * 1000)}"


def extract_synchronizer_token(html_text: str) -> str | None:
    match = _TOKEN_RE.search(html_text or "")
    return match.group(1) if match else None


class SubjectMismatchError(RuntimeError):
    """Search results returned for another subject than the requested one."""


class Banner9Client:
    """Stateful Banner 9 client; one session per enumeration thread (main)."""

    def __init__(self) -> None:
        self.session = requests.Session()
        self.headers: dict[str, str] = {
            "User-Agent": "Mozilla/5.0 Chrome/130",
            "Accept": "application/json, text/html,*/*",
            "X-Requested-With": "XMLHttpRequest",
        }

    def close(self) -> None:
        self.session.close()

    # -- term session -----------------------------------------------------
    def establish_term(self, term_code: str) -> str:
        """Re-establish the term session and return the fresh uid."""
        uid = _new_unique_session_id()
        selection = self.session.get(
            f"{BANNER9_BASE_URL}/ssb/term/termSelection",
            params={"mode": "search"},
            headers=self.headers,
            timeout=30,
        )
        selection.raise_for_status()
        token = extract_synchronizer_token(selection.text)
        if token:
            self.headers["X-Synchronizer-Token"] = token
        self.headers["Referer"] = (
            f"{BANNER9_BASE_URL}/ssb/term/termSelection?mode=search"
        )
        save = self.session.get(
            f"{BANNER9_BASE_URL}/ssb/term/saveTerm",
            params={"mode": "search", "term": term_code, "uniqueSessionId": uid},
            headers=self.headers,
            timeout=30,
        )
        save.raise_for_status()
        form = {
            "term": term_code,
            "studyPath": "",
            "studyPathText": "",
            "student": "",
            "altPin": "",
            "stu_pin": "",
            "holdPassword": "",
            "startDatepicker": "",
            "endDatepicker": "",
            "uniqueSessionId": uid,
        }
        search = self.session.post(
            f"{BANNER9_BASE_URL}/ssb/term/search",
            params={"mode": "search"},
            data=form,
            headers=self.headers,
            timeout=30,
        )
        search.raise_for_status()
        refreshed = self.session.get(
            f"{BANNER9_BASE_URL}/ssb/classSearch/classSearch",
            headers=self.headers,
            timeout=30,
        )
        refreshed.raise_for_status()
        token = extract_synchronizer_token(refreshed.text)
        if token:
            self.headers["X-Synchronizer-Token"] = token
        return uid

    def _prime_session(self) -> str:
        """Open a search session (termSelection only), as in spike 05."""
        uid = _new_unique_session_id()
        selection = self.session.get(
            f"{BANNER9_BASE_URL}/ssb/term/termSelection",
            params={"mode": "search"},
            headers=self.headers,
            timeout=30,
        )
        selection.raise_for_status()
        token = extract_synchronizer_token(selection.text)
        if token:
            self.headers["X-Synchronizer-Token"] = token
        self.headers["Referer"] = (
            f"{BANNER9_BASE_URL}/ssb/term/termSelection?mode=search"
        )
        return uid

    # -- terms / subjects / campuses --------------------------------------
    def get_terms(self, year: int) -> list[dict[str, Any]]:
        """List Banner terms for a year (offset is a 1-indexed page)."""
        uid = self._prime_session()
        terms: list[dict[str, Any]] = []
        page = 1
        while page <= 10:
            response = self.session.get(
                f"{BANNER9_BASE_URL}/ssb/classSearch/getTerms",
                params={
                    "searchTerm": str(year),
                    "offset": page,
                    "max": TERM_PAGE_SIZE,
                    "uniqueSessionId": uid,
                },
                headers=self.headers,
                timeout=30,
            )
            response.raise_for_status()
            payload = response.json()
            if not isinstance(payload, list) or not payload:
                break
            terms.extend(item for item in payload if isinstance(item, dict))
            if len(payload) < TERM_PAGE_SIZE:
                break
            page += 1
        return terms

    def get_subjects(self, term_code: str) -> list[dict[str, Any]]:
        """List subjects for a term, already term-established."""
        uid = self.establish_term(term_code)
        subjects: list[dict[str, Any]] = []
        page = 1
        while page <= 40:
            response = self.session.get(
                f"{BANNER9_BASE_URL}/ssb/classSearch/get_subject",
                params={
                    "searchTerm": "",
                    "term": term_code,
                    "startDatepicker": "",
                    "endDatepicker": "",
                    "offset": page,
                    "max": SUBJECT_PAGE_SIZE,
                    "uniqueSessionId": uid,
                },
                headers=self.headers,
                timeout=30,
            )
            response.raise_for_status()
            payload = response.json()
            if not isinstance(payload, list) or not payload:
                break
            subjects.extend(item for item in payload if isinstance(item, dict))
            if len(payload) < SUBJECT_PAGE_SIZE:
                break
            page += 1
        return subjects

    def get_campuses(self, term_code: str) -> list[dict[str, Any]]:
        """List Banner campuses for a term (diagnostics/reference data)."""
        uid = self.establish_term(term_code)
        response = self.session.get(
            f"{BANNER9_BASE_URL}/ssb/classSearch/get_campus",
            params={
                "term": term_code,
                "searchTerm": "",
                "offset": 1,
                "max": SUBJECT_PAGE_SIZE,
                "uniqueSessionId": uid,
            },
            headers=self.headers,
            timeout=30,
        )
        response.raise_for_status()
        payload = response.json()
        if isinstance(payload, list):
            return [item for item in payload if isinstance(item, dict)]
        return []

    # -- sections -----------------------------------------------------------
    def _search_results_page(
        self, term_code: str, subject: str, uid: str, page_offset: int
    ) -> dict[str, Any]:
        params = {
            "txt_term": term_code,
            "txt_subject": subject,
            "txt_courseNumber": "",
            "txt_keyword": "",
            "txt_campus": "",
            "txt_partOfTerm": "",
            "startTime": "",
            "endTime": "",
            "startDatepicker": "",
            "endDatepicker": "",
            "pageOffset": page_offset,
            "pageMaxSize": PAGE_MAX_SIZE,
            "sortColumn": "subjectCourseNumber",
            "sortDirection": "asc",
            "uniqueSessionId": uid,
        }
        response = self.session.get(
            f"{BANNER9_BASE_URL}/ssb/searchResults/searchResults",
            params=params,
            headers=self.headers,
            timeout=30,
        )
        response.raise_for_status()
        payload = response.json()
        if not isinstance(payload, dict):
            msg = f"searchResults returned a non-object payload for {subject}"
            raise SubjectMismatchError(msg)
        return payload

    def get_sections(
        self, term_code: str, subject: str
    ) -> tuple[list[dict[str, Any]], int | None]:
        """Enumerate every section of one subject in one fresh session.

        Re-establishes the term session first (spike 18). Raises
        :class:`SubjectMismatchError` when returned rows belong to another
        subject and :class:`requests.RequestException` on transport errors,
        each after :data:`MAX_SECTION_ATTEMPTS` attempts.
        """
        last_error: Exception | None = None
        for attempt in range(MAX_SECTION_ATTEMPTS):
            try:
                uid = self.establish_term(term_code)
                sections: list[dict[str, Any]] = []
                seen_crns: set[str] = set()
                total: int | None = None
                page_offset = 0
                while True:
                    payload = self._search_results_page(
                        term_code, subject, uid, page_offset
                    )
                    raw_total = payload.get("totalCount")
                    total = int(raw_total) if isinstance(raw_total, int) else None
                    data = payload.get("data") or []
                    if not isinstance(data, list):
                        data = []
                    rows = [row for row in data if isinstance(row, dict)]
                    for row in rows:
                        if str(row.get("subject") or "") != subject:
                            msg = (
                                f"searchResults subject mismatch for "
                                f"{term_code}/{subject}: "
                                f"got {row.get('subject')!r}"
                            )
                            raise SubjectMismatchError(msg)
                    fresh = []
                    for row in rows:
                        crn = str(row.get("courseReferenceNumber") or "")
                        if crn and crn in seen_crns:
                            continue
                        if crn:
                            seen_crns.add(crn)
                        fresh.append(row)
                    sections.extend(fresh)
                    if total is None or len(sections) >= total or not rows:
                        break
                    page_offset += len(rows)
                    if PAGE_SLEEP_SECONDS > 0:
                        time.sleep(PAGE_SLEEP_SECONDS)
                return sections, total
            except SubjectMismatchError:
                raise
            except (requests.RequestException, ValueError) as exc:
                last_error = exc
                if attempt + 1 < MAX_SECTION_ATTEMPTS:
                    time.sleep(1.0 * (attempt + 1))
        assert last_error is not None  # noqa: S101 - attempts >= 1
        raise last_error

    # -- raw downloads ------------------------------------------------------
    def download_terms(self, raw_dir: Path, year: int) -> list[dict[str, Any]]:
        terms = self.get_terms(year)
        banner9_dir = raw_dir / "banner9"
        banner9_dir.mkdir(parents=True, exist_ok=True)
        (banner9_dir / "terms.json").write_text(
            json.dumps({"year": year, "terms": terms}, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        return terms

    def download_subjects(
        self, raw_dir: Path, term_code: str
    ) -> list[dict[str, Any]]:
        subjects = self.get_subjects(term_code)
        banner9_dir = raw_dir / "banner9"
        banner9_dir.mkdir(parents=True, exist_ok=True)
        (banner9_dir / f"subjects_{term_code}.json").write_text(
            json.dumps(subjects, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        return subjects

    def download_sections(
        self, raw_dir: Path, term_code: str, subject: str
    ) -> tuple[list[dict[str, Any]], int | None]:
        sections, total = self.get_sections(term_code, subject)
        sections_dir = raw_dir / "banner9" / "sections"
        sections_dir.mkdir(parents=True, exist_ok=True)
        payload = {
            "term": term_code,
            "subject": subject,
            "totalCount": total,
            "sections": sections,
        }
        (sections_dir / f"{term_code}_{subject}.json").write_text(
            json.dumps(payload, ensure_ascii=False), encoding="utf-8"
        )
        return sections, total
