"""PDF text extraction and optional OCR fallback for image-only pages.

All UCR sources are PDFs (CEA study plans, GGH guides, ORI calendar/cortes).
Text is extracted with pypdf in plain and layout modes. Pages with
(virtually) no extractable text are image-only: when both ``tesseract`` and
``pdftoppm`` binaries exist they are OCRed page by page (``eng`` only; see
``OCR_CONFIGS`` for the measured ladder). Pages that stay empty after OCR
are checked for ink: blank/template-remnant pages (white or table rules
only) are reported as blank so they do not block a draw, while pages with
real ink that OCR could not read stay unresolved. Nothing is installed
automatically.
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
# Measured OCR ladder (eng only; the environment ships no "spa" data).
# 300 dpi uniform-block (psm 6) first: it recovers rotated/table scans
# that psm 3 mangles (CEA 120307: psm 3 yields sideways garbage with zero
# parseable courses; psm 6 yields the table) and reads ano/ciclo context
# lines far more reliably (320103: "I/II/III CICLO" vs "1/11/11l CICLO").
# The classic 200 dpi psm 3 and psm 4 follow as fallbacks; the caller may
# advance a page along the ladder when its OCR text parses poorly.
OCR_CONFIGS: tuple[tuple[int, int], ...] = ((300, 6), (200, 3), (300, 4))
# A zero-text page whose rendered ink is below this fraction is blank
# (white page or table-rule remnants only) and must not block a draw.
BLANK_INK_MAX_FRACTION = 0.01
INK_DARK_THRESHOLD = 128
INK_RENDER_DPI = 100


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


def ocr_pdf_page(
    pdf_path: Path,
    page_number: int,
    *,
    dpi: int = OCR_DPI,
    psm: int = 3,
) -> str | None:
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
                    str(dpi),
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
                [
                    "tesseract",
                    str(images[0]),
                    "stdout",
                    "-l",
                    "eng",
                    "--psm",
                    str(psm),
                ],
                check=True,
                capture_output=True,
                text=True,
                timeout=OCR_TIMEOUT_SECONDS,
            )
        except (OSError, subprocess.SubprocessError):
            return None
    return result.stdout or ""


def pgm_dark_fraction(data: bytes, dark_threshold: int = INK_DARK_THRESHOLD) -> float:
    """Fraction of dark pixels in a binary PGM (P5) image.

    Pure helper (unit-tested): parses the header tokens (magic, width,
    height, maxval, single whitespace) skipping ``#`` comments, then counts
    samples below ``dark_threshold`` (scaled to the maxval range).
    """
    tokens: list[bytes] = []
    idx = 0
    size = len(data)
    while len(tokens) < 4 and idx < size:
        byte = data[idx : idx + 1]
        if byte == b"#":
            newline = data.find(b"\n", idx)
            idx = size if newline < 0 else newline + 1
            continue
        if byte.isspace():
            idx += 1
            continue
        start = idx
        while idx < size and not data[idx : idx + 1].isspace():
            idx += 1
        tokens.append(data[start:idx])
    if len(tokens) < 4 or tokens[0] != b"P5":
        return 0.0
    maxval = int(tokens[3])
    threshold = dark_threshold * maxval // 255
    payload = data[idx + 1 :]
    if not payload:
        return 0.0
    if maxval > 255:  # 16-bit samples, big-endian per PGM spec
        samples = [
            int.from_bytes(payload[pos : pos + 2], "big")
            for pos in range(0, len(payload) - 1, 2)
        ]
        total = len(samples)
        dark = sum(1 for sample in samples if sample <= threshold)
    else:
        total = len(payload)
        dark = sum(1 for sample in payload if sample <= threshold)
    return dark / total if total else 0.0


def page_ink_fraction(pdf_path: Path, page_number: int) -> float | None:
    """Dark-pixel fraction of one rendered page (blank-page detection).

    Renders the page at low DPI as grayscale PGM and counts dark samples.
    Returns ``None`` when pdftoppm is unavailable or fails.
    """
    if shutil.which("pdftoppm") is None:
        return None
    with tempfile.TemporaryDirectory(prefix="ucr-ink-") as temp_dir:
        prefix = Path(temp_dir) / "page"
        try:
            subprocess.run(
                [
                    "pdftoppm",
                    "-gray",
                    "-r",
                    str(INK_RENDER_DPI),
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
            images = sorted(Path(temp_dir).glob("page*.pgm"))
            if not images:
                return None
            return pgm_dark_fraction(images[0].read_bytes())
        except (OSError, subprocess.SubprocessError):
            return None
