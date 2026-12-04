from ingest.sectionize import sectionize_text
from ingest.validate import MAX_CHARS, validate, write_report
from tests.ingest_fixtures import RULES_NO_INDEX, SAMPLE_ACT, big_act


def test_a_clean_document_passes_with_zero_mismatch():
    report = validate("example", sectionize_text(SAMPLE_ACT), full_name="The Example Trade Act, 2000")
    assert report.passed and report.mismatch_pct == 0.0
    assert report.expected_count == 7 and report.found_count == 7 and report.definitions_count == 3
    assert "## Result: PASSED" in report.markdown and "Example Trade Act" in report.markdown
    assert len(report.sample) == 10  # 7 sections + 3 definition rows = 10 rows in total


def test_the_two_percent_limit_is_exact():
    ok = validate("big", sectionize_text(big_act(100, skip=(5, 50))))  # 2 of 100 missing = 2.0%
    assert ok.mismatch_pct == 2.0 and ok.passed
    bad = validate("big", sectionize_text(big_act(100, skip=(5, 50, 70))))  # 3.0%
    assert bad.mismatch_pct == 3.0 and not bad.passed
    assert "3.0%" in bad.reasons[0] and bad.missing == ["5", "50", "70"]
    assert "## Result: FAILED" in bad.markdown and "### Missing" in bad.markdown


def test_extra_and_out_of_order_sections_count_towards_the_mismatch():
    extra = SAMPLE_ACT.replace("THE SCHEDULE\n[See", "6. Surprise addition.—A section the index does not list.\nTHE SCHEDULE\n[See")
    report = validate("example", sectionize_text(extra))
    assert report.extra == ["6"] and not report.passed
    assert round(report.mismatch_pct, 1) == round(100 / 7, 1)


def test_no_index_fails_unless_the_source_says_it_has_none():
    result = sectionize_text(RULES_NO_INDEX)
    strict = validate("rules", result)
    assert not strict.passed and "Arrangement of sections" in strict.reasons[0] and strict.mismatch_pct is None
    lenient = validate("rules", result, require_index=False)
    assert lenient.passed and "no index found" in lenient.markdown


def test_empty_result_fails():
    report = validate("nothing", sectionize_text("just some words with no sections at all\n"), require_index=False)
    assert not report.passed and "no sections were found" in report.reasons


def test_short_and_long_sections_are_flagged_for_review():
    text = (
        "ARRANGEMENT OF SECTIONS\n1. Omitted.\n2. Huge.\n3. Normal.\n"
        "1. Omitted.—[Omitted.]\n"
        "2. Huge.—" + ("word " * (MAX_CHARS // 5 + 100)) + "\n"
        "3. Normal.—This section has a perfectly ordinary amount of text in it.\n"
    )
    result = sectionize_text(text)
    report = validate("flags", result)
    assert report.short == ["1"] and report.long == ["2"]
    flagged = {s.section_no: s.needs_review for s in result.sections}
    assert flagged == {"1": True, "2": True, "3": False}
    assert "NEEDS REVIEW" in report.markdown


def test_definition_rows_inherit_the_review_flag_of_their_parent():
    huge = "word " * (MAX_CHARS // 5 + 100)
    text = (
        "ARRANGEMENT OF SECTIONS\n1. Definitions.\n2. Powers.\n"
        f"1. Definitions.—(1) “a” means {huge};\n(2) “c” means d;\n"
        "2. Powers.—An officer may enter a shop to inspect the goods on sale.\n"
    )
    result = sectionize_text(text)
    report = validate("defs", result)
    assert report.long == ["1"]
    flags = {s.section_no: s.needs_review for s in result.sections}
    assert flags == {"1": True, "1(1)": True, "1(2)": True, "2": False}


def test_sample_is_random_but_repeatable():
    result = sectionize_text(big_act(40))
    a = [s.section_no for s in validate("x", result, seed=1).sample]
    b = [s.section_no for s in validate("x", result, seed=1).sample]
    c = [s.section_no for s in validate("x", result, seed=2).sample]
    assert a == b and a != c and len(a) == 10
    default1 = [s.section_no for s in validate("same-code", result).sample]
    default2 = [s.section_no for s in validate("same-code", result).sample]
    assert default1 == default2  # a re-run of the same document gives the same sample


def test_the_report_asks_for_the_human_checks_and_records_the_source():
    from datetime import date

    report = validate("example", sectionize_text(SAMPLE_ACT), as_on=date(2024, 1, 31), source_url="https://example.org/x.pdf")
    md = report.markdown
    assert "Human checks" in md and "word for word" in md
    assert "2024-01-31" in md and "https://example.org/x.pdf" in md
    assert md.count("- [ ] matches the official text word for word") == 10


def test_write_report_creates_the_file(tmp_path):
    report = validate("example", sectionize_text(SAMPLE_ACT))
    path = write_report(report, tmp_path / "reports")
    assert path.name == "example.md" and path.read_text(encoding="utf-8").startswith("# Validation report: example")
    assert report.summary_line().startswith("example: PASSED")
