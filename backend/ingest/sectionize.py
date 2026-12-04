"""Step 2: clean text -> sections.

How it works
  1. Find the "Arrangement of sections" list and read the expected section numbers and headings from it.
  2. Find every place in the body that looks like a section start:  "12A. Heading.—text..."
  3. Use the list from step 1 to pick the real section starts (ignoring numbered lists inside sections).
  4. Cut the body at those starts. Remember the chapter each section sits in. Cut schedules out at the end.
  5. For a "Definitions" section, also create one row per defined term (section_no such as "2(7)").

Nothing here knows any law. It only recognises the layout of Indian Acts and Rules, and it reports what it
could not find so that a human can check (see validate.py).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from typing import Optional

DEFAULT_INDEX_MARKERS = [r"^\s*ARRANGEMENT\s+OF\s+(?:SECTIONS|RULES|ARTICLES)\s*$"]

# "12A. Heading text.—"  (also ".-" and ". —"). The heading may wrap onto up to two more lines.
# Amended Acts mark changed sections with a footnote number and bracket in front: "1[3A. Heading.—text]".
SECTION_START = re.compile(
    r"(?m)^(?:\d{0,3}\[)?(?P<num>\d{1,3}(?:[A-Z]{1,2})?)\.[ \t]+"  # an amended section may start "1[3A. ..."
    r"(?P<head>[^\n]{1,300}?(?:\n(?!\d{1,3}(?:[A-Z]{1,2})?\.[ \t])[^\n]{1,300}?){0,2}?)"
    r"[ \t]*\.[ \t]*(?:[—–]|-(?=\S))"
)
INDEX_ENTRY = re.compile(r"^(?P<num>\d{1,3}(?:[A-Z]{1,2})?)\.\s+(?P<head>.+)$")

ORDINALS = {
    "FIRST": 1, "SECOND": 2, "THIRD": 3, "FOURTH": 4, "FIFTH": 5,
    "SIXTH": 6, "SEVENTH": 7, "EIGHTH": 8, "NINTH": 9, "TENTH": 10,
}
SCHEDULE_LINE = re.compile(
    r"^(?:THE\s+)?(?:(?P<ord>" + "|".join(ORDINALS) + r")\s+)?SCHEDULES?(?:[\s\-–—]*(?P<num>[IVXLC]+|\d+))?\s*$"
)
CHAPTER_LINE = re.compile(
    r"^(?P<kind>CHAPTER|PART)[ \t]+(?P<num>[IVXLCDM]+[A-Z]?|\d+[A-Z]?)[ \t]*(?:[.—–:\-]+[ \t]*(?P<inline>.*))?$"
)
DEFINITIONS_HEADING = re.compile(r"^(?:definitions?(?:\s+and\s+interpretation)?|interpretation)\b", re.I)
CLAUSE_START = re.compile(r"^\(\s*(?:\d+[A-Z]{0,2}|[a-z]{1,4})\s*\)\s")
BLOCK_START = re.compile(r"^(?:Explanation|Illustration|Provided|Exception)\b")
TERM_START = re.compile(r"^\((?P<label>[^)\s]{1,5})\)\s*[“\"‘](?P<term>[^”\"’]{1,120})[”\"’]")


# ----------------------------------------------------------------------------- data
@dataclass
class IndexEntry:
    number: str  # "12A" or "Schedule-1"
    heading: str


@dataclass
class SectionRecord:
    section_no: str
    heading: str
    text: str
    parent_no: Optional[str] = None
    chapter: Optional[str] = None
    source_method: str = "regex"
    needs_review: bool = False


@dataclass
class Candidate:
    number: str
    start: int  # start of the line holding the number
    end: int  # just after the ".—"
    heading: str


@dataclass
class ParseResult:
    expected: list[IndexEntry]
    sections: list[SectionRecord]  # sections, schedules and definition rows, in document order
    missing: list[str] = field(default_factory=list)  # in the index, not found in the body
    out_of_order: list[str] = field(default_factory=list)  # found, but before the previous section
    extra: list[str] = field(default_factory=list)  # look like sections, but are not in the index
    has_index: bool = False
    body: str = ""  # the cleaned body text that was cut up (for the LLM fallback and --debug-dump)

    @property
    def top_level(self) -> list[SectionRecord]:
        return [s for s in self.sections if s.parent_no is None]


# ----------------------------------------------------------------------------- small helpers
def _roman(value: str) -> int:
    values = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100}
    total = 0
    for i, ch in enumerate(value):
        v = values[ch]
        total += -v if i + 1 < len(value) and values[value[i + 1]] > v else v
    return total


def _schedule_number(match: re.Match) -> int:
    if match.group("ord"):
        return ORDINALS[match.group("ord")]
    num = match.group("num")
    if not num:
        return 1
    return int(num) if num.isdigit() else _roman(num)


def _split_number(number: str) -> tuple[int, str]:
    m = re.fullmatch(r"(\d+)([A-Z]*)", number)
    return (int(m.group(1)), m.group(2)) if m else (0, number)


def _is_upperish(line: str) -> bool:
    letters = re.sub(r"[^A-Za-z]", "", line)
    return bool(letters) and letters == letters.upper() and len(line) <= 90 and not re.match(r"^\(?\d", line)


def _lines_with_offsets(text: str):
    pos = 0
    for line in text.split("\n"):
        yield pos, line
        pos += len(line) + 1


# ----------------------------------------------------------------------------- chapters and schedules
@dataclass
class Chapter:
    start: int
    end: int
    label: str


def find_chapters(text: str) -> list[Chapter]:
    lines = list(_lines_with_offsets(text))
    chapters: list[Chapter] = []
    i = 0
    while i < len(lines):
        pos, line = lines[i]
        m = CHAPTER_LINE.match(line.strip())
        if not m:
            i += 1
            continue
        title_parts: list[str] = []
        end = pos + len(line)
        consumed = 1
        inline = (m.group("inline") or "").strip()
        if inline:
            title_parts.append(inline)
        else:
            for k in (1, 2):  # the title is on the next one or two upper-case lines
                if i + k >= len(lines):
                    break
                npos, nline = lines[i + k]
                if _is_upperish(nline.strip()) and not CHAPTER_LINE.match(nline.strip()) and not SCHEDULE_LINE.match(nline.strip()):
                    title_parts.append(nline.strip())
                    end = npos + len(nline)
                    consumed = k + 1
                else:
                    break
        label = f"{m.group('kind')} {m.group('num')}"
        if title_parts:
            label += " – " + " ".join(title_parts)
        chapters.append(Chapter(pos, end, label))
        i += consumed
    return chapters


@dataclass
class ScheduleHit:
    start: int
    end: int  # end of the heading line
    number: int
    heading: str


def find_schedules(text: str, after: int = 0) -> list[ScheduleHit]:
    hits: list[ScheduleHit] = []
    seen: set[int] = set()
    for pos, line in _lines_with_offsets(text):
        if pos < after:
            continue
        m = SCHEDULE_LINE.match(line.strip())
        if m:
            n = _schedule_number(m)
            if n not in seen:
                seen.add(n)
                hits.append(ScheduleHit(pos, pos + len(line), n, line.strip()))
    return hits


# ----------------------------------------------------------------------------- text reflow
def reflow(text: str) -> str:
    """Joins wrapped lines into paragraphs. A new paragraph starts at a clause marker "(1)", "(a)", or at
    "Explanation", "Provided", "Illustration", "Exception"."""
    paragraphs: list[str] = []
    for raw in text.split("\n"):
        line = raw.strip()
        if not line:
            continue
        if not paragraphs or CLAUSE_START.match(line + " ") or BLOCK_START.match(line):
            paragraphs.append(line)
        else:
            paragraphs[-1] += " " + line
    return "\n".join(paragraphs)


# ----------------------------------------------------------------------------- index
def find_candidates(body: str) -> list[Candidate]:
    out = []
    for m in SECTION_START.finditer(body):
        heading = " ".join(m.group("head").split())
        if heading and len(heading) <= 300:
            out.append(Candidate(m.group("num"), m.start(), m.end(), heading))
    return out


def split_index_body(text: str, markers: Optional[list[str]] = None) -> tuple[Optional[str], str]:
    """Returns (index text or None, body text). The body starts at section 1 (including its chapter heading)."""
    patterns = [re.compile(p, re.I | re.M) for p in (markers or DEFAULT_INDEX_MARKERS)]
    found = [m for m in (p.search(text) for p in patterns) if m]
    if not found:
        return None, text
    marker = min(found, key=lambda m: m.start())
    first_number = "1"
    for line in text[marker.end() :].split("\n"):
        entry = INDEX_ENTRY.match(line.strip())
        if entry:
            first_number = entry.group("num")  # the first section listed in the index (normally "1")
            break
    first = next((c for c in find_candidates(text) if c.number == first_number and c.start > marker.end()), None)
    if first is None:
        return None, text
    body_start = first.start
    for chapter in reversed(find_chapters(text[: first.start])):  # keep "CHAPTER I / PRELIMINARY" with section 1
        if not text[chapter.end : first.start].strip():
            body_start = chapter.start
        break
    return text[marker.start() : body_start], text[body_start:]


def parse_index(index_text: str) -> list[IndexEntry]:
    entries: list[IndexEntry] = []
    current: Optional[IndexEntry] = None
    for raw in index_text.split("\n"):
        line = re.sub(r"\s*\.{3,}\s*\d*$", "", raw.strip())  # dot leaders and page numbers
        if not line:
            continue
        if re.match(r"^(?:ARRANGEMENT\s+OF\s+\w+|SECTIONS?|RULES?|CONTENTS|ARTICLES?)$", line, re.I):
            current = None
            continue
        if CHAPTER_LINE.match(line):
            current = None
            continue
        sched = SCHEDULE_LINE.match(line)
        if sched:
            current = IndexEntry(f"Schedule-{_schedule_number(sched)}", line)
            entries.append(current)
            continue
        entry = INDEX_ENTRY.match(line)
        if entry:
            current = IndexEntry(entry.group("num"), entry.group("head").strip())
            entries.append(current)
            continue
        # wrapped heading: keep adding lines until one ends with a full stop
        if current and not current.heading.endswith(".") and not _is_upperish(line):
            current.heading += " " + line
    for e in entries:
        e.heading = e.heading.rstrip(". ").strip()
    return entries


# ----------------------------------------------------------------------------- choosing the real section starts
def _plausible_next(prev: str, cur: str, max_gap: int = 3) -> bool:
    pi, ps = _split_number(prev)
    ci, cs = _split_number(cur)
    if ci == pi:
        return cs > ps
    return pi < ci <= pi + max_gap


def _norm_heading(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def _heading_matches(a: str, b: str) -> bool:
    return SequenceMatcher(None, _norm_heading(a), _norm_heading(b)).ratio() >= 0.85


def _select_guided(cands: list[Candidate], expected: list[IndexEntry]):
    """For each index entry (in order) pick its start in the body. If several lines start with the same number
    (a numbered list inside an earlier section, say), prefer the one whose heading equals the index heading."""
    by_number: dict[str, list[Candidate]] = {}
    for c in cands:
        by_number.setdefault(c.number, []).append(c)
    chosen: dict[str, Candidate] = {}
    missing: list[str] = []
    out_of_order: list[str] = []
    last = -1
    for entry in expected:
        after = [c for c in by_number.get(entry.number, []) if c.start > last]
        if after:
            pick = next((c for c in after if _heading_matches(c.heading, entry.heading)), after[0])
            chosen[entry.number] = pick
            last = pick.start
        elif by_number.get(entry.number):
            out_of_order.append(entry.number)
        else:
            missing.append(entry.number)
    return chosen, missing, out_of_order


def _select_unguided(cands: list[Candidate], max_gap: int):
    chosen: dict[str, Candidate] = {}
    prev: Optional[str] = None
    for c in cands:
        ok = (c.number == "1") if prev is None else _plausible_next(prev, c.number, max_gap)
        if ok and c.number not in chosen:
            chosen[c.number] = c
            prev = c.number
    return chosen


# ----------------------------------------------------------------------------- definitions
def _alpha_pos(label: str) -> int:
    """a=30, b=60 ... z=780; two letters sort just after their first letter: ha=241 (between h=240 and i=270),
    za=781 (just after z)."""
    first = ord(label[0]) - 96
    second = ord(label[1]) - 96 if len(label) == 2 else 0
    return first * 30 + second


def follows(prev: str, cur: str, max_gap: int = 4) -> bool:
    """Can clause label `cur` come after `prev` in a list of definitions? Small gaps are allowed because Acts keep
    placeholders such as "(d) [Omitted]" or skip withdrawn clauses:  4 -> 5, 4A; (h) -> (ha), (i); (c) -> (g)."""
    mp, mc = re.fullmatch(r"(\d+)([A-Z]{0,2})", prev), re.fullmatch(r"(\d+)([A-Z]{0,2})", cur)
    if mp and mc:
        pn, cn = int(mp.group(1)), int(mc.group(1))
        return mc.group(2) > mp.group(2) if cn == pn else pn < cn <= pn + max_gap
    if re.fullmatch(r"[a-z]{1,2}", prev) and re.fullmatch(r"[a-z]{1,2}", cur):
        return 0 < _alpha_pos(cur) - _alpha_pos(prev) <= 30 * max_gap
    return False


def _is_start_label(label: str, family: str) -> bool:
    """The first definition is normally (1) or (a); allow the first one or two to be missing."""
    if family == "numeric":
        return bool(re.fullmatch(r"[1-3]", label))
    return bool(re.fullmatch(r"[a-c]", label))


def _family(label: str) -> Optional[str]:
    if re.fullmatch(r"\d+[A-Z]{0,2}", label):
        return "numeric"
    if re.fullmatch(r"[a-z]{1,2}", label):
        return "alpha"
    return None


def split_definitions(section: SectionRecord) -> list[SectionRecord]:
    """One extra row per defined term. Only clauses that start with a quoted term, and that follow each other
    in order ((1) (2) (3)... or (a) (b) (c)... (za)), count as definitions. Sub-clauses and unrelated
    sub-sections such as "(2) Words and expressions used and not defined..." are therefore left alone."""
    if not DEFINITIONS_HEADING.match(section.heading.strip()):
        return []
    paragraphs = section.text.split("\n")
    parsed = []
    for index, para in enumerate(paragraphs):
        m = re.match(r"^\(([^)\s]{1,5})\)", para)
        if not m:
            continue
        label = m.group(1)
        term = TERM_START.match(para)
        parsed.append((index, label, term.group("term").strip(" ,.;") if term else None))

    best: list[tuple[int, str, str]] = []
    best_family = ""
    for family in ("numeric", "alpha"):
        accepted: list[tuple[int, str, str]] = []
        prev: Optional[str] = None
        for index, label, term in parsed:
            if _family(label) != family or not term:
                continue
            if (prev is None and _is_start_label(label, family)) or (prev is not None and follows(prev, label)):
                accepted.append((index, label, term))
                prev = label
        if len(accepted) > len(best):
            best, best_family = accepted, family
    if len(best) < 2:
        return []

    rows = []
    for i, (index, label, term) in enumerate(best):
        stop = best[i + 1][0] if i + 1 < len(best) else len(paragraphs)
        if i + 1 == len(best) and best_family == "alpha":
            # a numbered sub-section after the lettered list ends the last definition
            for j in range(index + 1, len(paragraphs)):
                if re.match(r"^\(\d+[A-Z]?\)\s", paragraphs[j]):
                    stop = j
                    break
        rows.append(
            SectionRecord(
                section_no=f"{section.section_no}({label})",
                heading=term,
                text="\n".join(paragraphs[index:stop]),
                parent_no=section.section_no,
                chapter=section.chapter,
                source_method=section.source_method,
                needs_review=section.needs_review,
            )
        )
    return rows


# ----------------------------------------------------------------------------- main entry point
def sectionize_text(
    text: str,
    index_markers: Optional[list[str]] = None,
    max_gap: int = 3,
    split_defs: bool = True,
) -> ParseResult:
    index_text, body = split_index_body(text, index_markers)
    expected = parse_index(index_text) if index_text else []
    has_index = bool(expected)
    expected_sections = [e for e in expected if not e.number.startswith("Schedule-")]
    expected_numbers = [e.number for e in expected_sections]
    expected_schedules = [e.number for e in expected if e.number.startswith("Schedule-")]

    cands = find_candidates(body)
    if has_index:
        chosen, missing, out_of_order = _select_guided(cands, expected_sections)
    else:
        chosen, missing, out_of_order = _select_unguided(cands, max_gap), [], []

    # things that look like sections but were not chosen and are not in the index
    known = set(expected_numbers) | set(chosen)
    extra: list[str] = []
    for c in cands:
        if c.number not in known and len(c.heading) <= 150 and c.heading[:1].isupper() and c.number not in extra:
            extra.append(c.number)

    ordered = sorted(chosen.values(), key=lambda c: c.start)
    chapters = find_chapters(body)
    last_start = ordered[-1].start if ordered else 0
    schedules = find_schedules(body, after=last_start)
    body_end_for_sections = schedules[0].start if schedules else len(body)

    def chapter_label(pos: int) -> Optional[str]:
        label = None
        for ch in chapters:
            if ch.start < pos:
                label = ch.label
            else:
                break
        return label

    def cut(a: int, b: int) -> str:
        pieces, cursor = [], a
        for ch in chapters:
            if ch.start >= a and ch.end <= b:
                pieces.append(body[cursor : ch.start])
                cursor = ch.end
        pieces.append(body[cursor:b])
        return reflow("\n".join(pieces))

    sections: list[SectionRecord] = []
    for i, c in enumerate(ordered):
        end = ordered[i + 1].start if i + 1 < len(ordered) else body_end_for_sections
        record = SectionRecord(
            section_no=c.number, heading=c.heading, text=cut(c.end, end), chapter=chapter_label(c.start)
        )
        sections.append(record)
        if split_defs:
            sections.extend(split_definitions(record))

    found_schedule_numbers = []
    for i, hit in enumerate(schedules):
        end = schedules[i + 1].start if i + 1 < len(schedules) else len(body)
        number = f"Schedule-{hit.number}"
        found_schedule_numbers.append(number)
        sections.append(
            SectionRecord(number, hit.heading, cut(hit.end, end))
        )
    for number in expected_schedules:
        if number not in found_schedule_numbers:
            missing.append(number)

    return ParseResult(
        expected=expected,
        sections=sections,
        missing=missing,
        out_of_order=out_of_order,
        extra=extra,
        has_index=has_index,
        body=body,
    )
