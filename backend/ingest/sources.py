"""Reads and checks sources.yaml."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Optional

import yaml

INGEST_DIR = Path(__file__).resolve().parent
PDF_DIR = INGEST_DIR / "pdfs"
REPORT_DIR = INGEST_DIR / "reports"
CACHE_DIR = INGEST_DIR / "cache"
SOURCES_FILE = INGEST_DIR / "sources.yaml"

CODE_RE = re.compile(r"^[a-z0-9_]{2,40}$")


class SourcesError(ValueError):
    """sources.yaml has a mistake. The message says which entry and what to fix."""


@dataclass
class Source:
    code: str
    short_name: str
    full_name: str
    year: int
    kind: str
    tier: int = 1
    pdf: str = ""
    download_page: Optional[str] = None
    source_url: Optional[str] = None
    as_on: Optional[date] = None
    verified: bool = False
    require_index: bool = True
    index_markers: list[str] = field(default_factory=list)
    strip_patterns: list[str] = field(default_factory=list)

    @property
    def pdf_path(self) -> Path:
        return PDF_DIR / self.pdf


def _parse_entry(raw: dict, position: int) -> Source:
    where = f"entry #{position + 1} ({raw.get('code', '?')})"
    for key in ("code", "short_name", "full_name", "year", "kind", "pdf"):
        if raw.get(key) in (None, ""):
            raise SourcesError(f"sources.yaml {where}: missing '{key}'")
    if not CODE_RE.match(str(raw["code"])):
        raise SourcesError(f"sources.yaml {where}: 'code' must be 2-40 lowercase letters, digits or underscores")
    if raw["kind"] not in ("act", "rules"):
        raise SourcesError(f"sources.yaml {where}: 'kind' must be 'act' or 'rules'")
    if not isinstance(raw["year"], int):
        raise SourcesError(f"sources.yaml {where}: 'year' must be a number such as 2019")
    if "/" in str(raw["pdf"]) or "\\" in str(raw["pdf"]):
        raise SourcesError(f"sources.yaml {where}: 'pdf' must be a file name only (the file goes in ingest/pdfs/)")
    as_on = raw.get("as_on")
    if as_on is not None and not isinstance(as_on, date):
        try:
            as_on = date.fromisoformat(str(as_on))
        except ValueError:
            raise SourcesError(f"sources.yaml {where}: 'as_on' must look like 2024-01-31") from None
    for key in ("index_markers", "strip_patterns"):
        for pattern in raw.get(key) or []:
            try:
                re.compile(pattern)
            except re.error as exc:
                raise SourcesError(f"sources.yaml {where}: bad regular expression in '{key}': {exc}") from None
    return Source(
        code=str(raw["code"]),
        short_name=str(raw["short_name"]),
        full_name=str(raw["full_name"]),
        year=raw["year"],
        kind=raw["kind"],
        tier=int(raw.get("tier", 1)),
        pdf=str(raw["pdf"]),
        download_page=raw.get("download_page"),
        source_url=raw.get("source_url"),
        as_on=as_on,
        verified=bool(raw.get("verified", False)),
        require_index=bool(raw.get("require_index", True)),
        index_markers=list(raw.get("index_markers") or []),
        strip_patterns=list(raw.get("strip_patterns") or []),
    )


def load_sources(path: Path = SOURCES_FILE) -> list[Source]:
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    entries = data.get("documents")
    if not isinstance(entries, list) or not entries:
        raise SourcesError("sources.yaml must contain a 'documents:' list")
    sources = [_parse_entry(raw, i) for i, raw in enumerate(entries)]
    seen: set[str] = set()
    for source in sources:
        if source.code in seen:
            raise SourcesError(f"sources.yaml: the code '{source.code}' is used twice")
        seen.add(source.code)
    return sources


def get_source(code: str, path: Path = SOURCES_FILE) -> Source:
    for source in load_sources(path):
        if source.code == code:
            return source
    known = ", ".join(s.code for s in load_sources(path))
    raise SourcesError(f"Unknown act '{code}'. Known codes: {known}")
