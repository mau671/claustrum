"""HTTP client for the UTN public site and Google Drive downloads.

The schedule guide is published as a Drive PDF index whose ``/Annots`` link
to one PDF per campus. Those Drive files download directly through
``uc?export=download&id=...`` (HTTP 200, no login); an HTML interstitial, if
Google ever serves one, is retried with its ``confirm`` token.
"""

from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Any

import requests

USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124 Safari/537.36"
)
_DRIVE_FILE_RE = re.compile(
    r"drive\.google\.com/(?:file/d/|open\?id=)([A-Za-z0-9_-]+)"
)
_FILENAME_STAR_RE = re.compile(r"filename\*=(?:UTF-8'')\"?([^\";]+)\"?", re.I)
_FILENAME_RE = re.compile(r'filename="?([^";]+)"?', re.I)


def drive_file_id(value: object) -> str | None:
    """Return the Drive file id from a URL or bare id, if present."""
    text = str(value or "")
    match = _DRIVE_FILE_RE.search(text)
    if match:
        return match.group(1)
    text = text.strip()
    if re.fullmatch(r"[A-Za-z0-9_-]{10,}", text):
        return text
    return None


def drive_download_url(file_id: str, confirm: str | None = None) -> str:
    url = f"https://drive.google.com/uc?export=download&id={file_id}"
    if confirm:
        url = (
            f"https://drive.google.com/uc?export=download&confirm={confirm}"
            f"&id={file_id}"
        )
    return url


def filename_from_content_disposition(header: object) -> str | None:
    raw = str(header or "")
    match = _FILENAME_STAR_RE.search(raw) or _FILENAME_RE.search(raw)
    if not match:
        return None
    name = match.group(1).strip()
    # Drive may send UTF-8 bytes mojibake-encoded as latin-1.
    try:
        repaired = name.encode("latin1").decode("utf-8")
        if "Ã" in name:
            name = repaired
    except (UnicodeEncodeError, UnicodeDecodeError):
        pass
    return name or None


def _confirm_token(html: str) -> str | None:
    patterns = (
        r"[?&]confirm=([0-9A-Za-z_-]+)",
        r'name="confirm"\s+value="([^"]+)"',
        r'name="id"\s+value="[^"]+"[^>]*>\s*<input[^>]*name="confirm"\s+value="([^"]+)"',
    )
    for pattern in patterns:
        match = re.search(pattern, html)
        if match:
            return match.group(1)
    return None


class UtnSiteClient:
    """Thin requests wrapper for the UTN site and Drive downloads."""

    def __init__(self, timeout: float = 60.0) -> None:
        self.timeout = timeout
        self.session = requests.Session()
        self.session.headers.update(
            {"User-Agent": USER_AGENT, "Accept": "*/*"}
        )

    def close(self) -> None:
        self.session.close()

    def get_text(self, url: str) -> tuple[str, str]:
        response = self.session.get(url, timeout=self.timeout)
        response.raise_for_status()
        return response.url, response.text

    def download_url(self, url: str, dest: Path) -> dict[str, Any]:
        """Download a direct URL (plan/calendar PDF) to ``dest``."""
        response = self.session.get(url, timeout=self.timeout)
        response.raise_for_status()
        data = response.content
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
        return {
            "status": response.status_code,
            "bytes": len(data),
            "md5": hashlib.md5(data).hexdigest(),
            "filename": filename_from_content_disposition(
                response.headers.get("content-disposition")
            ),
        }

    def download_drive_file(self, file_id: str, dest: Path) -> dict[str, Any]:
        """Download a Drive file by id, following the confirm interstitial."""
        info: dict[str, Any] = {"file_id": file_id}
        confirms: list[str | None] = [None]
        last_error: Exception | None = None
        for attempt in range(3):
            confirm = confirms[-1] if attempt == 0 else confirms.pop(0)
            url = drive_download_url(file_id, confirm)
            try:
                response = self.session.get(url, timeout=120, stream=True)
                response.raise_for_status()
                data = response.content
            except requests.RequestException as exc:
                last_error = exc
                continue
            content_type = (response.headers.get("content-type") or "").lower()
            if "text/html" in content_type or data[:512].lstrip().lower().startswith(
                b"<html"
            ):
                token = _confirm_token(data.decode("utf-8", errors="ignore"))
                if token and token not in confirms:
                    confirms.append(token)
                if confirms:
                    continue
                last_error = RuntimeError(
                    f"Drive interstitial without confirm token for {file_id}"
                )
                continue
            if not data.startswith(b"%PDF"):
                last_error = RuntimeError(
                    f"Drive download for {file_id} did not return a PDF "
                    f"({len(data)} bytes)"
                )
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)
            info.update(
                {
                    "status": response.status_code,
                    "bytes": len(data),
                    "md5": hashlib.md5(data).hexdigest(),
                    "filename": filename_from_content_disposition(
                        response.headers.get("content-disposition")
                    ),
                }
            )
            return info
        msg = f"Could not download Drive file {file_id}: {last_error}"
        raise RuntimeError(msg) from last_error
