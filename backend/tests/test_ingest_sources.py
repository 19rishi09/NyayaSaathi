import io
import sys

import pytest

from ingest.sources import SourcesError, get_source, load_sources
from ingest.textutil import safe_console, stem, tokenize


def write(tmp_path, body):
    path = tmp_path / "sources.yaml"
    path.write_text(body, encoding="utf-8")
    return path


GOOD = """documents:
  - code: abc2000
    short_name: Example Act, 2000
    full_name: The Example Act, 2000
    year: 2000
    kind: act
    pdf: abc2000.pdf
"""


def test_the_shipped_sources_file_is_valid_and_lists_the_planned_documents():
    sources = load_sources()
    codes = [s.code for s in sources]
    assert len(codes) == len(set(codes)) == 9
    tier1 = {s.code for s in sources if s.tier == 1}
    assert tier1 == {"cpa2019", "rti2005", "lma2009", "lmpc2011", "itact2000"}
    assert get_source("lmpc2011").kind == "rules" and get_source("cpa2019").year == 2019
    for s in sources:  # nothing is claimed as verified, and nothing invented as a source address or date
        assert s.verified is False and s.source_url is None and s.as_on is None
        assert s.pdf == f"{s.code}.pdf"


def test_a_minimal_entry_gets_sensible_defaults(tmp_path):
    s = load_sources(write(tmp_path, GOOD))[0]
    assert s.require_index is True and s.tier == 1 and s.index_markers == [] and s.as_on is None


def test_as_on_date_is_read(tmp_path):
    from datetime import date

    s = load_sources(write(tmp_path, GOOD + "    as_on: 2024-01-31\n"))[0]
    assert s.as_on == date(2024, 1, 31)


@pytest.mark.parametrize(
    "extra, message",
    [
        ("    kind: law\n", "'kind' must be"),
        ("    as_on: yesterday\n", "'as_on'"),
        ("    index_markers: ['(unclosed']\n", "regular expression"),
        ("    pdf: sub/folder.pdf\n", "file name only"),
    ],
)
def test_mistakes_are_explained(tmp_path, extra, message):
    body = GOOD.replace("    kind: act\n", "") if "kind:" in extra else GOOD
    if "pdf:" in extra:
        body = body.replace("    pdf: abc2000.pdf\n", "")
    with pytest.raises(SourcesError, match=message):
        load_sources(write(tmp_path, body + extra))


def test_missing_fields_duplicates_and_bad_codes(tmp_path):
    with pytest.raises(SourcesError, match="missing 'year'"):
        load_sources(write(tmp_path, GOOD.replace("    year: 2000\n", "")))
    with pytest.raises(SourcesError, match="used twice"):
        load_sources(write(tmp_path, GOOD + GOOD.replace("documents:\n", "")))
    with pytest.raises(SourcesError, match="'code' must be"):
        load_sources(write(tmp_path, GOOD.replace("abc2000", "Bad Code!", 1)))
    with pytest.raises(SourcesError, match="documents"):
        load_sources(write(tmp_path, "nothing: here\n"))
    with pytest.raises(SourcesError, match="Unknown act"):
        get_source("nope")


def test_tokenizer_and_console_helpers():
    assert tokenize("The prices of the packages were marked") == ["price", "package", "mark"]
    assert stem("penalties") == "penalty" and stem("class") == "class" and stem("is") == "is"
    old = sys.stdout
    sys.stdout = io.StringIO()  # has no reconfigure(errors=...) support that matters: must not crash
    try:
        safe_console()
    finally:
        sys.stdout = old
