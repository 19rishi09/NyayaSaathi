"""Step 3: check the result and write a report a human can read.

The report is the proof that the data is complete, and the checklist for the human tasks:
  * comparison with the official "Arrangement of sections" (missing / extra / out of order)
  * suspiciously short or long sections
  * 10 random sections to compare, word for word, with the official text
"""
from __future__ import annotations

import random
import zlib
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Optional

from ingest.sectionize import ParseResult, SectionRecord

MAX_MISMATCH_PCT = 2.0  # more than this share of the index not matched -> failure (exit code 1)
MIN_CHARS = 20
MAX_CHARS = 15_000
EXCERPT_CHARS = 3000


@dataclass
class Report:
    code: str
    full_name: str
    has_index: bool
    require_index: bool
    expected_count: int
    found_count: int  # sections and schedules (not the per-term definition rows)
    definitions_count: int
    missing: list[str]
    extra: list[str]
    out_of_order: list[str]
    short: list[str]
    long: list[str]
    mismatch_pct: Optional[float]
    passed: bool
    reasons: list[str] = field(default_factory=list)
    sample: list[SectionRecord] = field(default_factory=list)
    as_on: Optional[date] = None
    source_url: Optional[str] = None
    markdown: str = ""

    def summary_line(self) -> str:
        pct = "n/a (no index)" if self.mismatch_pct is None else f"{self.mismatch_pct:.1f}%"
        state = "PASSED" if self.passed else "FAILED"
        return (
            f"{self.code}: {state}  expected {self.expected_count}, found {self.found_count}, "
            f"missing {len(self.missing)}, extra {len(self.extra)}, out of order {len(self.out_of_order)}, "
            f"mismatch {pct}, definitions {self.definitions_count}"
        )


def validate(
    code: str,
    result: ParseResult,
    *,
    full_name: str = "",
    require_index: bool = True,
    seed: Optional[int] = None,
    sample_size: int = 10,
    as_on: Optional[date] = None,
    source_url: Optional[str] = None,
) -> Report:
    top = result.top_level
    reasons: list[str] = []

    short, long_ = [], []
    for rec in top:
        n = len(rec.text)
        if n < MIN_CHARS:
            short.append(rec.section_no)
            rec.needs_review = True
        elif n > MAX_CHARS:
            long_.append(rec.section_no)
            rec.needs_review = True
    flagged = {r.section_no for r in top if r.needs_review}
    for rec in result.sections:  # definition rows inherit the flag of their parent
        if rec.parent_no in flagged:
            rec.needs_review = True

    if not top:
        reasons.append("no sections were found")
    mismatch: Optional[float] = None
    if result.has_index:
        bad = len(result.missing) + len(result.extra) + len(result.out_of_order)
        mismatch = 100.0 * bad / max(1, len(result.expected))
        if mismatch > MAX_MISMATCH_PCT:
            reasons.append(f"{mismatch:.1f}% of the index does not match the text (limit {MAX_MISMATCH_PCT:.0f}%)")
    elif require_index:
        reasons.append(
            "no 'Arrangement of sections' list was found, so completeness cannot be checked "
            "(if this document really has none, set require_index: false in sources.yaml)"
        )

    rng = random.Random(seed if seed is not None else zlib.crc32(code.encode()))
    population = list(result.sections)
    picked = rng.sample(population, min(sample_size, len(population)))
    order = {id(r): i for i, r in enumerate(result.sections)}
    sample = sorted(picked, key=lambda r: order[id(r)])

    report = Report(
        code=code,
        full_name=full_name,
        has_index=result.has_index,
        require_index=require_index,
        expected_count=len(result.expected),
        found_count=len(top),
        definitions_count=len(result.sections) - len(top),
        missing=list(result.missing),
        extra=list(result.extra),
        out_of_order=list(result.out_of_order),
        short=short,
        long=long_,
        mismatch_pct=mismatch,
        passed=not reasons,
        reasons=reasons,
        sample=sample,
        as_on=as_on,
        source_url=source_url,
    )
    report.markdown = render_markdown(report)
    return report


def _excerpt(text: str) -> str:
    if len(text) <= EXCERPT_CHARS:
        return text
    return text[:EXCERPT_CHARS].rstrip() + f"\n[... cut: {len(text) - EXCERPT_CHARS} more characters ...]"


def render_markdown(r: Report) -> str:
    lines: list[str] = []
    state = "PASSED" if r.passed else "FAILED"
    lines.append(f"# Validation report: {r.code}" + (f" ({r.full_name})" if r.full_name else ""))
    lines.append("")
    lines.append(f"Generated: {date.today().isoformat()}")
    lines.append("")
    lines.append(f"## Result: {state}")
    for reason in r.reasons:
        lines.append(f"- {reason}")
    if r.passed:
        lines.append("- The sections match the official index within the allowed margin.")
    lines.append("")
    lines.append("| Check | Count |")
    lines.append("|---|---|")
    lines.append(f"| Entries in the official index | {r.expected_count if r.has_index else 'no index found'} |")
    lines.append(f"| Sections and schedules found | {r.found_count} |")
    lines.append(f"| Definition rows (one per defined term) | {r.definitions_count} |")
    lines.append(f"| Missing (in the index, not in the text) | {len(r.missing)} |")
    lines.append(f"| Extra (in the text, not in the index) | {len(r.extra)} |")
    lines.append(f"| Out of order | {len(r.out_of_order)} |")
    lines.append(f"| Shorter than {MIN_CHARS} characters | {len(r.short)} |")
    lines.append(f"| Longer than {MAX_CHARS:,} characters | {len(r.long)} |")
    pct = "n/a" if r.mismatch_pct is None else f"{r.mismatch_pct:.1f}% (limit {MAX_MISMATCH_PCT:.0f}%)"
    lines.append(f"| Mismatch | {pct} |")
    lines.append("")

    def listing(title: str, items: list[str], hint: str) -> None:
        if items:
            lines.append(f"### {title}")
            lines.append(hint)
            lines.append("")
            lines.append(", ".join(items))
            lines.append("")

    listing("Missing", r.missing, "In the official index but not found in the text. Check the PDF and the debug dump.")
    listing("Extra", r.extra, "Look like sections but are not in the index (new sections added later, or numbered lists).")
    listing("Out of order", r.out_of_order, "Found only before the previous section; they were not used.")
    listing("Very short", r.short, "Marked needs_review. A real short section is fine (for example 'Omitted').")
    listing("Very long", r.long, "Marked needs_review. A section may not have been split at the right place.")

    lines.append("## Human checks (not done by the tool)")
    lines.append("")
    lines.append(f"- [ ] Compare the {len(r.sample)} sample sections below, word for word, with the official PDF")
    lines.append(f"- [ ] Record the 'as on' date of the official text. sources.yaml currently says: {r.as_on or 'not set'}")
    lines.append(f"- [ ] Record where the PDF came from. sources.yaml currently says: {r.source_url or 'not set'}")
    lines.append("")
    lines.append(f"## Sample for spot-checking ({len(r.sample)} random sections)")
    lines.append("")
    for rec in r.sample:
        kind = "definition" if rec.parent_no else "section"
        lines.append(f"### {rec.section_no}: {rec.heading}")
        lines.append(f"{kind}" + (f" of {rec.parent_no}" if rec.parent_no else "") + f" | {len(rec.text)} characters"
                     + (f" | {rec.chapter}" if rec.chapter else "") + (" | NEEDS REVIEW" if rec.needs_review else ""))
        lines.append("")
        lines.append("```text")
        lines.append(_excerpt(rec.text))
        lines.append("```")
        lines.append("- [ ] matches the official text word for word")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def write_report(report: Report, directory: Path) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{report.code}.md"
    path.write_text(report.markdown, encoding="utf-8")
    return path
