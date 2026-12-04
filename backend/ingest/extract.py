"""Step 1: official PDF -> clean plain text.

The cleaning is deliberately conservative. It removes only things that are clearly not law text
(repeated page headers and footers, page numbers, Gazette boilerplate, Hindi lines in bilingual PDFs)
and fixes words split across lines. It never rewrites or reorders legal wording.
"""
from __future__ import annotations

import re
import unicodedata
from collections import Counter
from pathlib import Path
from typing import Iterable, Optional

# Whole-line patterns for Gazette boilerplate. Extra patterns can be added per document in sources.yaml.
DEFAULT_STRIP_PATTERNS = [
    r"^(THE\s+)?GAZETTE\s+OF\s+INDIA.*$",
    r"^REGD?\.?\s*NO\..*$",
    r"^PUBLISHED\s+BY\s+AUTHORITY\s*$",
    r"^EXTRAORDINARY\s*$",
    r"^\[?PART\s+(II|III)\s*[—–-]\s*Sec(tion|\.).*$",
    r"^\(Legislative\s+Department\)\s*$",
    r"^MINISTRY\s+OF\s+LAW\s+AND\s+JUSTICE\s*$",
]

_PAGE_NUMBER_RE = re.compile(r"^\s*(?:[-–—]\s*)?(?:page\s+)?\d{1,4}(?:\s+of\s+\d{1,4})?(?:\s*[-–—])?\s*$", re.I)
_DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")
_LETTER_RE = re.compile(r"[^\W\d_]", re.UNICODE)
_HYPHEN_BREAK_RE = re.compile(r"(?<=[A-Za-z])-\n(?=[a-z])")
ZONE = 3  # lines at the top and bottom of every page that may hold a running header or footer
MAX_HEADER_CHARS = 90  # running headers and footers are short; body lines are not


def is_mostly_devanagari(line: str) -> bool:
    """True for Hindi lines. Bilingual PDFs carry both languages; the project keeps the English text."""
    letters = _LETTER_RE.findall(line)
    if not letters:
        return bool(_DEVANAGARI_RE.search(line))
    return sum(1 for ch in letters if _DEVANAGARI_RE.match(ch)) / len(letters) > 0.5


def _normalise_line(line: str) -> str:
    line = line.replace("\u00ad", "").replace("\xa0", " ").replace("\u200b", "")
    line = re.sub(r"[ \t\f\v]+", " ", line)
    return line.strip()


def _shape(line: str) -> str:
    """A line with its digits blurred, so "Page 3" and "Page 4" count as the same running footer."""
    return re.sub(r"\d+", "#", line.lower())


def clean_pages(
    pages: Iterable[str],
    extra_strip_patterns: Optional[list[str]] = None,
    repeat_ratio: float = 0.4,
) -> str:
    """Turns the raw text of each page into one clean text. Pure function (no files), easy to test."""
    patterns = [re.compile(p, re.I) for p in DEFAULT_STRIP_PATTERNS + list(extra_strip_patterns or [])]

    cleaned_pages: list[list[str]] = []
    for raw in pages:
        text = unicodedata.normalize("NFC", raw or "")
        lines = [_normalise_line(line) for line in text.split("\n")]
        lines = [line for line in lines if line and not is_mostly_devanagari(line)]
        cleaned_pages.append(lines)

    # running headers / footers: the same line (ignoring digits) at the top or bottom of many pages
    usable = [p for p in cleaned_pages if p]
    repeated: set[str] = set()
    if len(usable) >= 3:
        counts: Counter[str] = Counter()
        for lines in usable:
            zone = set(lines[:ZONE]) | set(lines[-ZONE:])
            counts.update({_shape(line) for line in zone if len(line) <= MAX_HEADER_CHARS})
        repeated = {shape for shape, n in counts.items() if n / len(usable) >= repeat_ratio and not _is_structural(shape)}

    out_lines: list[str] = []
    for lines in cleaned_pages:
        for i, line in enumerate(lines):
            in_zone = i < ZONE or i >= len(lines) - ZONE
            near_edge = i < 2 or i >= len(lines) - 2
            if in_zone and _shape(line) in repeated:
                continue
            if near_edge and _PAGE_NUMBER_RE.match(line):
                continue
            if any(p.match(line) for p in patterns):
                continue
            out_lines.append(line)

    text = "\n".join(out_lines)
    text = _HYPHEN_BREAK_RE.sub("", text)  # "consum-\ner" -> "consumer"
    return text.strip() + "\n" if text.strip() else ""


def _is_structural(shape: str) -> bool:
    """Lines that are law text or structure, never a running header or footer, even if a short one repeats:
    chapter / part / schedule headings, section starts ("12. ..."), clause markers ("(2) ...", "(a) ..."),
    provisos and explanations, and anything that ends like a sentence."""
    if re.match(r"^(?:chapter\b|part\b|schedule\b|provided\b|explanation\b|illustration\b)", shape):
        return True
    if re.match(r"^(?:#[a-z]{0,2}\.|\([#a-z]{1,3}\))", shape):
        return True
    return shape.endswith((".", ";", ":", ",", "—", "–"))


def extract_pdf(path: Path, extra_strip_patterns: Optional[list[str]] = None) -> str:
    """Reads a PDF with PyMuPDF and returns clean text. Scanned (image-only) PDFs have no text layer."""
    import pymupdf

    with pymupdf.open(path) as doc:
        pages = [page.get_text("text") for page in doc]
    if not any(p.strip() for p in pages):
        raise ValueError(
            f"{Path(path).name} has no readable text. It is probably a scanned image. "
            "Download the text version of the PDF from the official site (not a scan)."
        )
    return clean_pages(pages, extra_strip_patterns)
