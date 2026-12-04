import re

from ingest.sectionize import (
    find_chapters,
    find_schedules,
    parse_index,
    reflow,
    sectionize_text,
    split_definitions,
    split_index_body,
    SectionRecord,
)
from tests.ingest_fixtures import ALPHA_DEFS_ACT, RULES_NO_INDEX, SAMPLE_ACT


def by_no(result):
    return {s.section_no: s for s in result.sections}


# ---------------------------------------------------------------- index
def test_index_is_read_with_wrapped_headings_chapters_and_schedule():
    index_text, body = split_index_body(SAMPLE_ACT)
    entries = parse_index(index_text)
    assert [e.number for e in entries] == ["1", "2", "3", "3A", "4", "5", "Schedule-1"]
    assert dict((e.number, e.heading) for e in entries)["3A"] == "Penalty for marking a higher price"
    assert body.lstrip().startswith("CHAPTER I")  # section 1 keeps its chapter heading
    assert "ARRANGEMENT" not in body


def test_dot_leaders_and_page_numbers_in_the_index_are_ignored():
    entries = parse_index("ARRANGEMENT OF SECTIONS\n1. Short title ........ 3\n2. Definitions.\n")
    assert [(e.number, e.heading) for e in entries] == [("1", "Short title"), ("2", "Definitions")]


# ---------------------------------------------------------------- splitting
def test_sections_are_split_with_headings_and_text():
    r = sectionize_text(SAMPLE_ACT)
    assert r.has_index and not r.missing and not r.extra and not r.out_of_order
    s = by_no(r)
    assert [x.section_no for x in r.top_level] == ["1", "2", "3", "3A", "4", "5", "Schedule-1"]
    assert s["1"].heading == "Short title and commencement"
    assert s["1"].text.startswith("(1) This Act may be called the Example Trade Act, 2000.")
    assert "(2) It extends to the whole of the fictional country." in s["1"].text
    assert s["3A"].heading == "Penalty for marking a higher price"  # heading wrapped over two lines
    assert s["3A"].text.startswith("Whoever sells a package")


def test_provisos_and_explanations_stay_inside_their_section():
    s = by_no(sectionize_text(SAMPLE_ACT))
    assert "Provided that a trader may mark a lower price." in s["3"].text
    assert "Explanation.—A person who only carries packages is not a trader." in s["2"].text


def test_chapters_are_recorded_and_their_headings_removed_from_the_text():
    s = by_no(sectionize_text(SAMPLE_ACT))
    assert s["1"].chapter == "CHAPTER I – PRELIMINARY"
    assert s["3"].chapter == "CHAPTER II – WEIGHTS AND PRICES"
    assert "CHAPTER II" not in s["2"].text and "WEIGHTS AND PRICES" not in s["2"].text
    assert s["Schedule-1"].chapter is None


def test_schedule_is_cut_from_the_last_section():
    s = by_no(sectionize_text(SAMPLE_ACT))
    assert "THE SCHEDULE" not in s["5"].text
    assert s["Schedule-1"].heading == "THE SCHEDULE"
    assert s["Schedule-1"].text.startswith("[See section 3A]")


def test_other_dash_styles_in_headings_work():
    text = "ARRANGEMENT OF SECTIONS\n1. Short title.\n2. Powers.\n3. Duty.\n1. Short title.-This is a hyphen style.\n2. Powers. —The space style.\n3. Duty.–The en dash style.\n"
    r = sectionize_text(text)
    assert not r.missing and [s.section_no for s in r.top_level] == ["1", "2", "3"]
    assert by_no(r)["2"].text == "The space style."


def test_numbered_lists_inside_a_section_are_not_sections():
    text = (
        "ARRANGEMENT OF SECTIONS\n1. Rules.\n2. Duty.\n"
        "1. Rules.—The trader shall:\n1. mark the price.—first duty;\n2. keep the bill.—second duty.\n"
        "2. Duty.—Every trader has the duties above.\n"
    )
    r = sectionize_text(text)
    s = by_no(r)
    assert [x.section_no for x in r.top_level] == ["1", "2"]
    assert "mark the price" in s["1"].text and "keep the bill" in s["1"].text
    assert s["2"].text.startswith("Every trader has the duties above.")


def test_lettered_sections_follow_the_index_order():
    text = "ARRANGEMENT OF SECTIONS\n12. First.\n12A. Second.\n12B. Third.\n13. Fourth.\n" \
           "12. First.—Text one is here.\n12A. Second.—Text two is here.\n12B. Third.—Text three is here.\n13. Fourth.—Text four is here.\n"
    r = sectionize_text(text)
    assert [s.section_no for s in r.top_level] == ["12", "12A", "12B", "13"] and not r.missing


# ---------------------------------------------------------------- problems are reported, not hidden
def test_a_section_missing_from_the_body_is_reported():
    broken = SAMPLE_ACT.replace("4. Powers of inspectors.—An inspector may enter any shop during working hours.\n", "")
    r = sectionize_text(broken)
    assert r.missing == ["4"]
    assert [s.section_no for s in r.top_level] == ["1", "2", "3", "3A", "5", "Schedule-1"]


def test_a_missing_schedule_is_reported():
    r = sectionize_text(SAMPLE_ACT.split("THE SCHEDULE\n[See")[0])
    assert r.missing == ["Schedule-1"]


def test_an_extra_section_not_in_the_index_is_reported():
    extra = SAMPLE_ACT.replace("THE SCHEDULE\n[See", "6. Surprise addition.—A section the index does not list.\nTHE SCHEDULE\n[See")
    r = sectionize_text(extra)
    assert r.extra == ["6"]


def test_a_section_found_only_before_the_previous_one_is_out_of_order():
    swapped = SAMPLE_ACT.replace(
        "4. Powers of inspectors.—An inspector may enter any shop during working hours.\n"
        "5. Complaint to the Authority.—Any buyer may complain to the Authority about a price above the printed price.\n",
        "5. Complaint to the Authority.—Any buyer may complain.\n4. Powers of inspectors.—An inspector may enter any shop.\n",
    )
    r = sectionize_text(swapped)
    # the index says 4 then 5; the text has 5 first, so 5 is the one found "before the previous section"
    assert r.out_of_order == ["5"] and "5" not in [x.section_no for x in r.top_level]


# ---------------------------------------------------------------- no index
def test_without_an_index_sections_are_found_in_order():
    r = sectionize_text(RULES_NO_INDEX)
    assert not r.has_index
    assert [s.section_no for s in r.top_level] == ["1", "2", "3", "3A", "4", "Schedule-1", "Schedule-2"]
    assert by_no(r)["Schedule-2"].heading == "THE SECOND SCHEDULE"
    assert not r.missing


def test_without_an_index_a_stray_number_is_not_a_section():
    text = "1. First.—Text of one.\n2. Second.—Text of two.\n40. Stray.—Not a plausible next number.\n3. Third.—Text of three.\n"
    r = sectionize_text(text)
    assert [s.section_no for s in r.top_level] == ["1", "2", "3"] and r.extra == ["40"]


def test_schedule_numbering_styles():
    hits = find_schedules("x\nTHE FIRST SCHEDULE\na\nSCHEDULE II\nb\nSCHEDULE-3\nc\nTHE SCHEDULE\nd\nin the Schedule it says\n")
    assert [(h.number, h.heading) for h in hits] == [(1, "THE FIRST SCHEDULE"), (2, "SCHEDULE II"), (3, "SCHEDULE-3")]


def test_chapter_styles():
    chapters = find_chapters("CHAPTER I\nPRELIMINARY\ntext\nCHAPTER II.—THE AUTHORITY\ntext\nPART III\nGENERAL PROVISIONS\nMORE TITLE\n1. Short.—x")
    assert [c.label for c in chapters] == ["CHAPTER I – PRELIMINARY", "CHAPTER II – THE AUTHORITY", "PART III – GENERAL PROVISIONS MORE TITLE"]


# ---------------------------------------------------------------- definitions
def test_numbered_definitions_become_one_row_per_term():
    s = by_no(sectionize_text(SAMPLE_ACT))
    assert s["2(1)"].heading == "package" and s["2(1)"].parent_no == "2"
    assert s["2(2)"].heading == "maximum retail price"
    assert "inclusive of all taxes" in s["2(2)"].text and "package" in s["2(2)"].text  # wrapped line joined
    assert s["2(3)"].text.startswith("(3) “trader” means")
    assert "2" in s and s["2"].parent_no is None  # the whole section is still stored too


def test_lettered_definitions_with_inserted_and_double_letters():
    r = sectionize_text(ALPHA_DEFS_ACT)
    s = by_no(r)
    # (d) and (e) are "[Omitted.]" placeholders: the list must continue past them
    assert [k for k in s if k.startswith("2(")] == ["2(a)", "2(b)", "2(c)", "2(g)", "2(h)", "2(ha)", "2(i)", "2(j)"]
    assert s["2(ha)"].heading == "hash function"
    assert "(ii) processes data;" in s["2(b)"].text  # sub-clauses belong to their definition
    assert "Words and expressions" not in s["2(j)"].text  # the numbered sub-section ends the last definition
    assert s["2(j)"].text.endswith("data held by two bodies.")


def test_sub_clauses_are_not_mistaken_for_definitions():
    rec = SectionRecord("2", "Definitions", reflow(
        "(1) In this Act—\n(a) “alpha” means one;\n(i) not a definition;\n(ii) also not;\n(b) “beta” means two."))
    rows = split_definitions(rec)
    assert [r.section_no for r in rows] == ["2(a)", "2(b)"]


def test_only_definitions_sections_are_split():
    rec = SectionRecord("5", "Powers", "(1) “alpha” means one;\n(2) “beta” means two;")
    assert split_definitions(rec) == []


def test_one_lonely_quoted_clause_is_not_split():
    rec = SectionRecord("2", "Definitions", "(1) “alpha” means one only.")
    assert split_definitions(rec) == []


def test_clause_order_allows_small_gaps_only():
    from ingest.sectionize import follows

    assert follows("4", "5") and follows("4", "4A") and follows("4A", "4B") and follows("4A", "5")
    assert follows("4", "6") and not follows("4", "12") and not follows("5", "4") and not follows("4A", "4")
    assert follows("h", "ha") and follows("ha", "i") and follows("h", "i")
    assert follows("c", "g") and not follows("c", "j") and not follows("b", "a")
    assert follows("y", "z") and follows("z", "za") and follows("za", "zb")
    assert not follows("4", "a") and not follows("a", "4")


def test_a_full_lettered_list_runs_through_z_za_zb():
    letters = [chr(c) for c in range(ord("a"), ord("z") + 1)] + ["za", "zb"]
    text = "(1) In this Act—\n" + "\n".join(f"({l}) “term {l}” means something;" for l in letters)
    rows = split_definitions(SectionRecord("2", "Definitions", text))
    assert [r.section_no for r in rows] == [f"2({l})" for l in letters]
    assert rows[-1].heading == "term zb"


def test_reflow_joins_wrapped_lines_but_keeps_clauses_apart():
    out = reflow("(1) The trader shall\nmark the price.\n(2) The buyer may\ncomplain.\nExplanation.—A person\nincludes a firm.")
    assert out.split("\n") == ["(1) The trader shall mark the price.", "(2) The buyer may complain.", "Explanation.—A person includes a firm."]


def test_headings_have_no_stray_whitespace_or_dashes():
    for s in sectionize_text(SAMPLE_ACT).sections:
        assert s.heading == s.heading.strip() and not re.search(r"[—–]$", s.heading)


def test_amended_sections_with_footnote_brackets_are_found():
    text = (
        "ARRANGEMENT OF SECTIONS\n1. Short title.\n2. Powers.\n2A. New power.\n"
        "1. Short title.—This Act may be called the Example Act, 2001.\n"
        "2. Powers.—An officer may enter a shop.\n"
        "3[2A. New power.—An officer may also seize goods.]\n"
    )
    r = sectionize_text(text)
    assert not r.missing and [s.section_no for s in r.top_level] == ["1", "2", "2A"]
    assert by_no(r)["2A"].heading == "New power"
