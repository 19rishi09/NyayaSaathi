import pytest

from ingest.extract import clean_pages, extract_pdf, is_mostly_devanagari
from tests.ingest_fixtures import make_pdf

BODIES = [
    "Alpha clause about weights and measures that applies to every trader in the market.",
    "Beta clause explaining how a complaint may be made to the authority named here.",
    "Gamma clause on penalties for repeated offences by the same person or firm.",
    "Delta clause on the powers of the inspector to enter premises and seize goods.",
]


def _pages(extra="", dash="—"):
    return [
        f"THE EXAMPLE TRADE ACT, 2000\n{n}. Heading {n}.{dash}{body}\n{extra}Page {n}\n- {n} -"
        for n, body in enumerate(BODIES, start=1)
    ]


def test_running_headers_and_page_numbers_are_removed():
    text = clean_pages(_pages())
    assert "THE EXAMPLE TRADE ACT, 2000" not in text
    assert "Page 1" not in text and "- 2 -" not in text
    assert "1. Heading 1.—Alpha clause" in text and "4. Heading 4.—Delta clause" in text


def test_short_law_lines_that_repeat_are_kept():
    text = clean_pages(_pages(extra="(2) It extends to the whole country.\n"))
    assert text.count("(2) It extends to the whole country.") == 4  # a clause, not a header


def test_hindi_lines_are_dropped_and_english_kept():
    pages = [f"सत्यमेव जयते\nयह एक परीक्षण है {n}\n{n}. Heading.—English text number {n} stays here." for n in range(1, 4)]
    text = clean_pages(pages)
    assert "सत्यमेव" not in text and "परीक्षण" not in text
    assert "English text number 2 stays here." in text
    assert is_mostly_devanagari("यह एक परीक्षण है") and not is_mostly_devanagari("This Act")
    assert not is_mostly_devanagari("Section 5 (पाँच)")  # mostly English


def test_hyphenated_line_breaks_are_joined_but_dashes_are_not():
    text = clean_pages(["The consum-\ner shall pay.\nA price — see below —\nnext line.\nA non-\nrefundable fee."])
    assert "The consumer shall pay." in text
    assert "price — see below —\nnext line." in text  # an em dash is not a hyphen
    assert "non-\nrefundable" in text or "nonrefundable" in text


def test_hyphen_before_a_capital_letter_is_kept():
    text = clean_pages(["The Central Government-\nNotified body."])
    assert "Government-\nNotified" in text


def test_gazette_boilerplate_and_extra_patterns():
    pages = ["THE GAZETTE OF INDIA EXTRAORDINARY\nREGD. NO. D. L.-33004/99\nPUBLISHED BY AUTHORITY\nCUSTOM FOOTER LINE\n1. Heading.—Real text of the section."]
    text = clean_pages(pages, extra_strip_patterns=[r"^CUSTOM FOOTER.*$"])
    assert text.strip() == "1. Heading.—Real text of the section."


def test_empty_input_gives_empty_text():
    assert clean_pages([]) == ""
    assert clean_pages(["", "  "]) == ""


def test_extract_pdf_round_trip(tmp_path):
    path = tmp_path / "act.pdf"
    # PyMuPDF's built-in font has no em dash, so the generated test PDF uses ".-" (real PDFs embed their own fonts)
    make_pdf(path, _pages(dash="-"))
    text = extract_pdf(path)
    assert "1. Heading 1.-Alpha clause" in text and "4. Heading 4.-Delta clause" in text
    assert "THE EXAMPLE TRADE ACT, 2000" not in text  # repeated header removed


def test_scanned_pdf_gives_a_helpful_error(tmp_path):
    import pymupdf

    path = tmp_path / "scan.pdf"
    doc = pymupdf.open()
    doc.new_page()
    doc.save(str(path))
    doc.close()
    with pytest.raises(ValueError, match="scanned"):
        extract_pdf(path)
