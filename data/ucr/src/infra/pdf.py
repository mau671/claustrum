"""PDF text extraction and optional OCR fallback for image-only pages.

All UCR sources are PDFs (CEA study plans, GGH guides, ORI calendar/cortes).
Text is extracted with pypdf in plain and layout modes. Pages with
(virtually) no extractable text are image-only: when both ``tesseract`` and
``pdftoppm`` binaries exist in the environment they are OCRed page by page
(``eng``); when they do not, the page is left empty and the caller records
the plan/page as incompletely drawn. Nothing is installed automatically.
"""

from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path

from pypdf import PdfReader

ZERO_TEXT_MIN_CHARS = 20
OCR_TIMEOUT_SECONDS = 120
OCR_DPI = 200


def extract_page_texts(path: Path) -> list[str]:
    reader = PdfReader(str(path))
    return [(page.extract_text() or "") for page in reader.pages]


def extract_layout_texts(path: Path) -> list[str]:
    """Layout-mode text per page (empty string where extraction fails)."""
    reader = PdfReader(str(path))
    texts: list[str] = []
    for page in reader.pages:
        try:
            texts.append(page.extract_text(extraction_mode="layout") or "")
        except Exception:  # noqa: BLE001 - layout is best-effort per page
            texts.append("")
    return texts


def is_zero_text(text: str) -> bool:
    return len(text.strip()) < ZERO_TEXT_MIN_CHARS


def ocr_available() -> bool:
    return shutil.which("tesseract") is not None and shutil.which("pdftoppm") is not None


def ocr_pdf_page(pdf_path: Path, page_number: int) -> str | None:
    """OCR one 1-based page with pdftoppm + tesseract (eng).

    Returns the recognized text, or ``None`` when a tool is missing, fails
    or times out.
    """
    if not ocr_available():
        return None
    with tempfile.TemporaryDirectory(prefix="ucr-ocr-") as temp_dir:
        prefix = Path(temp_dir) / "page"
        try:
            subprocess.run(
                [
                    "pdftoppm",
                    "-png",
                    "-r",
                    str(OCR_DPI),
                    "-f",
                    str(page_number),
                    "-l",
                    str(page_number),
                    str(pdf_path),
                    str(prefix),
                ],
                check=True,
                capture_output=True,
                timeout=OCR_TIMEOUT_SECONDS,
            )
            images = sorted(Path(temp_dir).glob("page*.png"))
            if not images:
                return None
            result = subprocess.run(
                ["tesseract", str(images[0]), "stdout", "-l", "eng"],
                check=True,
                capture_output=True,
                text=True,
                timeout=OCR_TIMEOUT_SECONDS,
            )
        except (OSError, subprocess.SubprocessError):
            return None
    return result.stdout or ""
