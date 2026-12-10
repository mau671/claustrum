"""DSpace client (documentos.una.ac.cr, DSpace 6 Mirage2).

Protocol measured in spike 10: item pages live at
``/handle/unadocs/{id}`` and expose bitstream links
``/bitstream/handle/unadocs/{id}/{file}.pdf?sequence=N&isAllowed=y``.
Downloads sporadically abort on the first attempt (TSPD/reset), so each
bitstream is retried once. Spike 10 also measured that a Chrome
User-Agent triggers the TSPD challenge on this host while the plain
``Mozilla/5.0`` UA does not; that measured protocol is kept here.
"""

from __future__ import annotations

import json
import re
import time
import unicodedata
import urllib.parse
from pathlib import Path
from typing import Any

import requests
from bs4 import BeautifulSoup

from src.infra.una_api.client import PLAIN_USER_AGENT
from src.infra.una_api.client import UnaApiClient

DSPACE_BASE_URL = "https://documentos.una.ac.cr"
MAX_ATTEMPTS = 2
RETRY_DELAY_SECONDS = 1.0

_PDF_MAGIC = b"%PDF"
_UNSAFE_CHARS_RE = re.compile(r"[^A-Za-z0-9._-]+")


def slugify_filename(name: str) -> str:
    """Stable ASCII slug for a bitstream filename (externalPlanId part)."""
    text = urllib.parse.unquote(str(name or ""))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    text = text.lower()
    text = re.sub(r"\.pdf$", "", text, flags=re.IGNORECASE)
    slug = _UNSAFE_CHARS_RE.sub("-", text).strip("-._")
    slug = re.sub(r"-{2,}", "-", slug)
    return slug[:60].strip("-") or "plan"


def bitstream_filename(href: str) -> str:
    path = urllib.parse.urlparse(str(href or "")).path
    return urllib.parse.unquote(path.rsplit("/", 1)[-1])


def parse_item_page(html_text: str, handle: str) -> dict[str, Any]:
    """Extract title and bitstreams from a DSpace item page (pure)."""
    soup = BeautifulSoup(html_text or "", "html.parser")
    heading = soup.find("h2")
    title = heading.get_text(" ", strip=True) if heading else ""
    bitstreams: list[dict[str, str]] = []
    seen_hrefs: set[str] = set()
    for anchor in soup.find_all("a", href=True):
        href = str(anchor["href"])
        if "/bitstream/handle/" not in href or href in seen_hrefs:
            continue
        seen_hrefs.add(href)
        bitstreams.append(
            {
                "text": anchor.get_text(" ", strip=True),
                "href": href,
                "filename": bitstream_filename(href),
            }
        )
    return {"handle": str(handle), "title": title, "bitstreams": bitstreams}


class DSpaceClient(UnaApiClient):
    """Downloader for DSpace items and their PDF bitstreams."""

    def __init__(self) -> None:
        super().__init__(user_agent=PLAIN_USER_AGENT)

    def fetch_item_page(self, handle: str) -> dict[str, Any]:
        response = self.get_with_retries(
            f"{DSPACE_BASE_URL}/handle/unadocs/{handle}",
            attempts=MAX_ATTEMPTS,
            delays=(RETRY_DELAY_SECONDS,),
        )
        return parse_item_page(response.text, handle)

    def download_bitstream(self, href: str) -> bytes:
        """Download one bitstream, retrying once (TSPD/reset measured)."""
        url = href if href.startswith("http") else f"{DSPACE_BASE_URL}{href}"
        last_error: Exception | None = None
        for attempt in range(MAX_ATTEMPTS):
            try:
                response = self.get(url, timeout=60)
                if response.content[:4] != _PDF_MAGIC:
                    msg = (
                        f"bitstream did not return a PDF "
                        f"({response.status_code}, {len(response.content)} bytes): "
                        f"{href}"
                    )
                    raise ValueError(msg)
                return response.content
            except (requests.RequestException, ValueError) as exc:
                last_error = exc
                if attempt + 1 < MAX_ATTEMPTS:
                    time.sleep(RETRY_DELAY_SECONDS)
        assert last_error is not None  # noqa: S101 - attempts >= 1
        raise last_error

    def download_raw(self, raw_dir: Path, handles: list[str]) -> list[dict[str, Any]]:
        """Download every WP-linked item and its bitstreams.

        Only handles linked from WP posts are fetched (grado collection
        13575 plus posgrado items such as 13646 when a WP post points
        there); collections are never crawled.
        """
        pdf_dir = raw_dir / "dspace" / "pdfs"
        pdf_dir.mkdir(parents=True, exist_ok=True)
        index: list[dict[str, Any]] = []
        for handle in handles:
            entry: dict[str, Any] = {
                "handle": handle,
                "title": "",
                "bitstreams": [],
                "pdfs": [],
                "error": None,
            }
            try:
                page = self.fetch_item_page(handle)
            except Exception as exc:  # noqa: BLE001 - recorded, sync continues
                entry["error"] = f"{type(exc).__name__}: {exc}"
                index.append(entry)
                continue
            entry["title"] = page["title"]
            entry["bitstreams"] = page["bitstreams"]
            for bitstream in page["bitstreams"]:
                filename = bitstream.get("filename") or "plan.pdf"
                slug = slugify_filename(filename)
                external_plan_id = f"{handle}-{slug}"
                record: dict[str, Any] = {
                    "file": filename,
                    "slug": slug,
                    "externalPlanId": external_plan_id,
                    "href": bitstream.get("href", ""),
                    "status": "error",
                    "path": "",
                    "error": None,
                }
                try:
                    content = self.download_bitstream(bitstream.get("href", ""))
                    stored = pdf_dir / f"{external_plan_id}.pdf"
                    stored.write_bytes(content)
                    record["status"] = "saved"
                    record["path"] = str(stored.relative_to(raw_dir))
                    record["bytes"] = len(content)
                except Exception as exc:  # noqa: BLE001 - recorded per PDF
                    record["error"] = f"{type(exc).__name__}: {exc}"
                entry["pdfs"].append(record)
            index.append(entry)
            print(
                f"[dspace] handle={handle} title={entry['title']!r} "
                f"pdfs={len(entry['pdfs'])}",
                flush=True,
            )
        (raw_dir / "dspace").mkdir(parents=True, exist_ok=True)
        (raw_dir / "dspace" / "index.json").write_text(
            json.dumps(index, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        return index
