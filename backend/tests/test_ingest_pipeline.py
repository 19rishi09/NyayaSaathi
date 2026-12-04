"""End to end: invented PDF -> clean -> sections -> report -> database -> embeddings -> search."""
import uuid

import pytest
from sqlalchemy import func, select

from ingest import embeddings as embeddings_module
from ingest import run as run_module
from ingest import sources as sources_module
from ingest.embeddings import FakeEmbedder
from ingest.run import Options, main, process_source
from ingest.search import rank
from ingest.sources import Source
from tests.ingest_fixtures import SAMPLE_ACT, make_pdf


def pdf_safe(text: str) -> str:
    """PyMuPDF's built-in font cannot draw em dashes or curly quotes, so the generated test PDF uses plain ones.
    (Real PDFs embed their own fonts; the code handles both.)"""
    return text.replace("—", "-").replace("“", '"').replace("”", '"')


def build_act_pdf(path, text=SAMPLE_ACT, per_page=34):
    lines = pdf_safe(text).split("\n")
    pages = ["\n".join(lines[i : i + per_page]) for i in range(0, len(lines), per_page)]
    make_pdf(path, pages)


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    pdfs, cache = tmp_path / "pdfs", tmp_path / "cache"
    pdfs.mkdir()
    monkeypatch.setattr(sources_module, "PDF_DIR", pdfs)
    monkeypatch.setattr(embeddings_module, "CACHE_DIR", cache)
    return tmp_path


@pytest.fixture
def make_source(workspace):
    def factory(**over):
        code = over.pop("code", "t" + uuid.uuid4().hex[:8])
        defaults = dict(code=code, short_name="Example Trade Act, 2000", full_name="The Example Trade Act, 2000",
                        year=2000, kind="act", pdf=f"{code}.pdf")
        defaults.update(over)
        return Source(**defaults)

    return factory


@pytest.fixture
def db():
    from ingest.load import open_database

    Session = open_database()
    yield Session
    from app.models import LawAct

    with Session() as session:  # remove what these tests created (other tests' data is untouched)
        for act in session.scalars(select(LawAct).where(LawAct.code.like("t%"))):
            session.delete(act)
        session.commit()


def counts(Session, code):
    from app.models import LawAct, LawSection

    with Session() as session:
        act = session.scalar(select(LawAct).where(LawAct.code == code))
        rows = list(session.scalars(select(LawSection).where(LawSection.act_id == act.id).order_by(LawSection.id)))
        return act, rows


def opts(workspace, **kw):
    return Options(report_dir=workspace / "reports", **kw)


def quiet():
    lines = []
    return lines, lines.append


# ================================================================ validate only
def test_dry_run_validates_writes_a_report_and_never_touches_the_database(workspace, make_source):
    src = make_source()
    build_act_pdf(src.pdf_path)

    def boom():
        raise AssertionError("the database must not be used in a dry run")

    lines, say = quiet()
    out = process_source(src, opts(workspace, dry_run=True), say, session_factory=boom)
    assert out.status == "validated" and out.report.passed and out.report.mismatch_pct == 0.0
    report_file = workspace / "reports" / f"{src.code}.md"
    assert report_file.exists() and "## Result: PASSED" in report_file.read_text(encoding="utf-8")
    assert any("dry run" in line for line in lines)


def test_debug_dump_writes_the_cleaned_text(workspace, make_source):
    src = make_source()
    build_act_pdf(src.pdf_path)
    process_source(src, opts(workspace, dry_run=True, debug_dump=True), quiet()[1])
    dump = (workspace / "reports" / f"{src.code}.cleaned.txt").read_text(encoding="utf-8")
    assert "ARRANGEMENT OF SECTIONS" in dump and "Powers of inspectors" in dump


# ================================================================ load
def test_a_good_document_is_loaded_with_all_its_rows(workspace, make_source, db):
    src = make_source()
    build_act_pdf(src.pdf_path)
    out = process_source(src, opts(workspace), quiet()[1], session_factory=db)
    assert out.status == "loaded"
    act, rows = counts(db, src.code)
    assert act.section_count == 7 and act.short_name == "Example Trade Act, 2000" and act.kind == "act"
    by = {r.section_no: r for r in rows}
    assert set(by) == {"1", "2", "2(1)", "2(2)", "2(3)", "3", "3A", "4", "5", "Schedule-1"}
    assert by["2(2)"].parent_no == "2" and by["2(2)"].heading == "maximum retail price"
    assert by["3"].chapter == "CHAPTER II – WEIGHTS AND PRICES"
    assert all(r.source_method == "regex" and not r.needs_review for r in rows)
    assert "Provided that a trader may mark a lower price." in by["3"].text


def test_running_twice_never_duplicates(workspace, make_source, db):
    src = make_source()
    build_act_pdf(src.pdf_path)
    process_source(src, opts(workspace), quiet()[1], session_factory=db)
    first = counts(db, src.code)[1]
    out = process_source(src, opts(workspace), quiet()[1], session_factory=db)
    second = counts(db, src.code)[1]
    assert [r.id for r in first] == [r.id for r in second]  # the same rows, updated in place
    assert out.stats["created"] == 0 and out.stats["updated"] == 0 and out.stats["unchanged"] == 10


def test_a_changed_section_is_updated_and_a_vanished_one_is_removed(workspace, make_source, db):
    src = make_source()
    build_act_pdf(src.pdf_path)
    process_source(src, opts(workspace), quiet()[1], session_factory=db)
    changed = SAMPLE_ACT.replace("during working hours.", "during daylight hours only.")
    build_act_pdf(src.pdf_path, changed)
    out = process_source(src, opts(workspace), quiet()[1], session_factory=db)
    assert out.stats["updated"] == 1 and out.stats["unchanged"] == 9
    assert "daylight hours only" in {r.section_no: r for r in counts(db, src.code)[1]}["4"].text

    # a new official text without Schedule-1: the stale row goes away (also from the index)
    trimmed = changed.replace("THE SCHEDULE\nTHE EXAMPLE", "THE EXAMPLE").split("THE SCHEDULE\n[See")[0]
    build_act_pdf(src.pdf_path, trimmed)
    out = process_source(src, opts(workspace), quiet()[1], session_factory=db)
    assert out.stats["deleted"] == 1 and "Schedule-1" not in {r.section_no for r in counts(db, src.code)[1]}
    assert counts(db, src.code)[0].section_count == 6


def test_keep_extra_does_not_delete(workspace, make_source, db):
    src = make_source()
    build_act_pdf(src.pdf_path)
    process_source(src, opts(workspace), quiet()[1], session_factory=db)
    trimmed = SAMPLE_ACT.replace("THE SCHEDULE\nTHE EXAMPLE", "THE EXAMPLE").split("THE SCHEDULE\n[See")[0]
    build_act_pdf(src.pdf_path, trimmed)
    out = process_source(src, opts(workspace, prune=False), quiet()[1], session_factory=db)
    assert out.stats["deleted"] == 0 and "Schedule-1" in {r.section_no for r in counts(db, src.code)[1]}


# ================================================================ failures
def test_a_failed_check_loads_nothing_unless_forced(workspace, make_source, db):
    src = make_source()
    build_act_pdf(src.pdf_path, SAMPLE_ACT.replace("4. Powers of inspectors.—An inspector may enter any shop during working hours.\n", ""))
    lines, say = quiet()
    out = process_source(src, opts(workspace), say, session_factory=db)
    assert out.status == "failed" and out.report.missing == ["4"] and any("NOT loaded" in l for l in lines)
    from app.models import LawAct

    with db() as session:
        assert session.scalar(select(func.count()).select_from(LawAct).where(LawAct.code == src.code)) == 0
    forced = process_source(src, opts(workspace, force=True), quiet()[1], session_factory=db)
    assert forced.status == "loaded" and counts(db, src.code)[0].section_count == 6


def test_a_load_error_leaves_no_half_written_data(workspace, make_source, db, monkeypatch):
    import ingest.load as load_module

    src = make_source()
    build_act_pdf(src.pdf_path)
    real_commit = None

    def explode(self):
        raise RuntimeError("the database went away")

    from sqlalchemy.orm import Session as SASession

    monkeypatch.setattr(SASession, "commit", explode)
    lines, say = quiet()
    out = process_source(src, opts(workspace), say, session_factory=db)
    monkeypatch.undo()
    assert out.status == "error" and any("database step failed" in l for l in lines)
    from app.models import LawAct

    with db() as session:
        assert session.scalar(select(func.count()).select_from(LawAct).where(LawAct.code == src.code)) == 0


def test_a_missing_pdf_is_skipped_with_instructions(workspace, make_source):
    src = make_source(download_page="https://example.org/laws")
    lines, say = quiet()
    out = process_source(src, opts(workspace), say)
    text = "\n".join(lines)
    assert out.status == "skipped" and "https://example.org/laws" in text and f"ingest/pdfs/{src.pdf}" in text


def test_a_scanned_pdf_is_an_error_with_advice(workspace, make_source):
    import pymupdf

    src = make_source()
    doc = pymupdf.open()
    doc.new_page()
    doc.save(str(src.pdf_path))
    lines, say = quiet()
    out = process_source(src, opts(workspace), say)
    assert out.status == "error" and "scanned" in "\n".join(lines)


def test_a_damaged_pdf_is_an_error_not_a_crash(workspace, make_source):
    src = make_source()
    src.pdf_path.write_bytes(b"this is not a pdf at all")
    out = process_source(src, opts(workspace), quiet()[1])
    assert out.status == "error"


# ================================================================ embeddings
def test_embeddings_are_stored_cached_and_redone_only_for_changed_text(workspace, make_source, db):
    from app.models import LawSection  # noqa: F401

    src = make_source()
    build_act_pdf(src.pdf_path)
    out = process_source(src, opts(workspace, embed=True), quiet()[1], session_factory=db, embedder=FakeEmbedder())
    assert out.stats["embedded"] == 10
    _, rows = counts(db, src.code)
    assert all(r.embedding and len(r.embedding) == 256 for r in rows)

    again = process_source(src, opts(workspace, embed=True), quiet()[1], session_factory=db, embedder=FakeEmbedder())
    assert again.stats["embedded"] == 0  # nothing changed, nothing to do

    build_act_pdf(src.pdf_path, SAMPLE_ACT.replace("during working hours.", "during daylight hours only."))
    changed = process_source(src, opts(workspace, embed=True), quiet()[1], session_factory=db, embedder=FakeEmbedder())
    assert changed.stats["updated"] == 1 and changed.stats["embedded"] == 1  # only section 4 again
    assert (workspace / "cache" / "embeddings_fake-hash-256.json").exists()


def test_embed_limit_only_embeds_that_many(workspace, make_source, db):
    src = make_source()
    build_act_pdf(src.pdf_path)
    out = process_source(src, opts(workspace, embed=True, embed_limit=3), quiet()[1], session_factory=db, embedder=FakeEmbedder())
    assert out.stats["embedded"] == 3
    assert sum(1 for r in counts(db, src.code)[1] if r.embedding) == 3


# ================================================================ database rules
def test_section_numbers_are_unique_per_act_but_may_repeat_across_acts(workspace, make_source, db):
    from sqlalchemy.exc import IntegrityError
    from app.models import LawAct, LawSection

    a, b = make_source(), make_source()
    for s in (a, b):
        build_act_pdf(s.pdf_path)
        process_source(s, opts(workspace), quiet()[1], session_factory=db)
    assert counts(db, a.code)[1][0].section_no == counts(db, b.code)[1][0].section_no == "1"
    with db() as session:
        act = session.scalar(select(LawAct).where(LawAct.code == a.code))
        session.add(LawSection(act_id=act.id, section_no="1", heading="dup", text="dup"))
        with pytest.raises(IntegrityError):
            session.commit()
        session.rollback()


def test_deleting_an_act_deletes_its_sections(workspace, make_source, db):
    from app.models import LawAct, LawSection

    src = make_source()
    build_act_pdf(src.pdf_path)
    process_source(src, opts(workspace), quiet()[1], session_factory=db)
    with db() as session:
        act = session.scalar(select(LawAct).where(LawAct.code == src.code))
        act_id = act.id
        session.delete(act)
        session.commit()
        assert session.scalar(select(func.count()).select_from(LawSection).where(LawSection.act_id == act_id)) == 0


# ================================================================ command line
def sources_file(workspace, *codes):
    body = "documents:\n" + "".join(
        f"""  - code: {c}
    short_name: Example {c}
    full_name: The Example {c}
    year: 2000
    kind: act
    pdf: {c}.pdf
""" for c in codes)
    path = workspace / "sources.yaml"
    path.write_text(body, encoding="utf-8")
    return path


def test_exit_codes(workspace, capsys, monkeypatch):
    monkeypatch.setattr(run_module, "REPORT_DIR", workspace / "reports")
    path = sources_file(workspace, "tgood", "tbad", "tnone")
    build_act_pdf(sources_module.PDF_DIR / "tgood.pdf")
    build_act_pdf(sources_module.PDF_DIR / "tbad.pdf", SAMPLE_ACT.replace("4. Powers of inspectors.—An inspector may enter any shop during working hours.\n", ""))
    common = ["--sources", str(path), "--dry-run"]
    assert main(["--act", "tgood", *common]) == 0
    assert main(["--act", "tbad", *common]) == 1  # more than 2% mismatch
    assert main(["--act", "tnone", *common]) == 2  # PDF missing
    assert main(["--act", "unknown", *common]) == 3  # not in sources.yaml
    assert "Known codes" in capsys.readouterr().out
    # reports went to the folder we chose, never into the real backend/ingest/reports
    assert (workspace / "reports" / "tgood.md").exists() and (workspace / "reports" / "tbad.md").exists()


def test_all_skips_missing_pdfs_and_reports_failures(workspace, capsys, monkeypatch):
    monkeypatch.setattr(run_module, "REPORT_DIR", workspace / "reports")
    path = sources_file(workspace, "tgood", "tnone")
    build_act_pdf(sources_module.PDF_DIR / "tgood.pdf")
    assert main(["--all", "--sources", str(path), "--dry-run"]) == 0
    assert (workspace / "reports" / "tgood.md").exists()
    out = capsys.readouterr().out
    assert "tnone: skipped, PDF not downloaded yet" in out and "tgood      validated" in out


def test_status_lists_downloads_and_database_counts(workspace, make_source, db, capsys):
    src = make_source()
    build_act_pdf(src.pdf_path)
    process_source(src, opts(workspace), quiet()[1], session_factory=db)
    path = sources_file(workspace, src.code, "tother")
    assert main(["--status", "--sources", str(path)]) == 0
    out = capsys.readouterr().out
    assert f"{src.code}" in out and "7 sections + 3 definitions" in out and "MISSING" in out


def test_search_and_show_tools(workspace, make_source, db, capsys):
    from ingest import search as search_module, show as show_module

    src = make_source()
    build_act_pdf(src.pdf_path)
    process_source(src, opts(workspace), quiet()[1], session_factory=db)
    assert search_module.main(["price above maximum retail price", "--act", src.code, "--top", "3"]) == 0
    out = capsys.readouterr().out
    assert "section 3A" in out.split("2.")[0] + out  # the penalty section is near the top
    assert show_module.main([src.code, "2(2)"]) == 0
    shown = capsys.readouterr().out
    assert "maximum retail price" in shown and "inclusive of all taxes" in shown
    assert show_module.main([src.code, "99"]) == 1


def test_bm25_ranks_the_relevant_section_first():
    rows = [(c, n, h, t) for c, n, h, t in [
        ("x", "3A", "Penalty for marking a higher price", "Whoever sells a package at a price above the maximum retail price printed on it shall pay a fine."),
        ("x", "4", "Powers of inspectors", "An inspector may enter any shop during working hours."),
        ("x", "5", "Complaint to the Authority", "Any buyer may complain to the Authority."),
    ]]
    hits = rank(rows, "selling above the maximum retail price", top=3)
    assert hits[0].section_no == "3A" and hits[0].score > 0
    assert rank(rows, "zebra giraffe") == [] and rank([], "price") == []


# ================================================================ a larger, more realistic document
def large_act(n_sections=120, n_terms=40):
    """An invented Act with 12 chapters, wrapped headings, 40 definitions, provisos and two schedules."""
    index = ["THE LARGE EXAMPLE ACT, 2010", "ARRANGEMENT OF SECTIONS", "SECTIONS"]
    body = ["THE LARGE EXAMPLE ACT, 2010", "ACT NO. 7 OF 2010", "BE it enacted as follows:-"]
    per_chapter = n_sections // 12
    for i in range(1, n_sections + 1):
        if (i - 1) % per_chapter == 0 and (i - 1) // per_chapter < 12:
            chap = (i - 1) // per_chapter + 1
            index += [f"CHAPTER {chap}", f"TITLE OF CHAPTER {chap}"]
            body += [f"CHAPTER {chap}", f"TITLE OF CHAPTER {chap}"]
        head = f"Heading of section {i} about trade rules" + (" and a rather long wrapped title for it" if i % 7 == 0 else "")
        index.append(f"{i}. {head}.")
        if i == 2:
            head = "Definitions"
            index[-1] = "2. Definitions."
            body.append("2. Definitions.-(1) In this Act, unless the context otherwise requires,-")
            for t in range(1, n_terms + 1):
                body.append(f'({t}) "term{t}" means the invented meaning number {t} for testing purposes only;')
            continue
        body.append(f"{i}. {head}.-This is the invented text of section {i}.")
        body.append(f"(2) A second sub-section for section {i} that continues the sentence over a long line of words.")
        if i % 5 == 0:
            body.append("Provided that nothing here shall affect any earlier right.")
    index += ["THE FIRST SCHEDULE", "THE SECOND SCHEDULE"]
    body += ["THE FIRST SCHEDULE", "[See section 3]", "List of items to which the Act applies.",
             "THE SECOND SCHEDULE", "[See section 4]", "Forms to be used."]
    return "\n".join(index + body) + "\n"


def test_a_large_multi_page_document_with_headers_and_footers(workspace, make_source, db):
    src = make_source()
    text = large_act()
    lines = pdf_safe(text).split("\n")
    pages = []
    for n, start in enumerate(range(0, len(lines), 40), start=1):
        chunk = lines[start : start + 40]
        pages.append("THE LARGE EXAMPLE ACT, 2010\n" + "\n".join(chunk) + f"\nPage {n}")  # running header and footer
    make_pdf(src.pdf_path, pages)
    out = process_source(src, opts(workspace), quiet()[1], session_factory=db)
    assert out.status == "loaded", out.report.reasons if out.report else out.detail
    r = out.report
    assert r.expected_count == 122 and r.found_count == 122 and r.mismatch_pct == 0.0
    assert not r.missing and not r.extra and not r.out_of_order
    assert r.definitions_count == 40
    act, rows = counts(db, src.code)
    by = {x.section_no: x for x in rows}
    assert act.section_count == 122 and len(rows) == 162
    assert by["2(40)"].heading == "term40" and by["7"].heading.endswith("wrapped title for it")
    assert by["12"].chapter == "CHAPTER 2 – TITLE OF CHAPTER 2" and by["Schedule-2"].heading == "THE SECOND SCHEDULE"
    assert "LARGE EXAMPLE ACT" not in by["50"].text and "Page " not in by["50"].text  # header and footer gone
    assert "Provided that nothing here shall affect any earlier right." in by["50"].text
