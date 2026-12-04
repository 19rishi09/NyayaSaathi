"""Where the law-loading tool (Prompt 1) meets the case engine and the chat."""
from app.services import llm, retrieval
from app.services.retrieval import Index, Section, cosine
from ingest.embeddings import FakeEmbedder


def _load(code, text, method, review, heading="Price"):
    """Stores a one-section Act through the real loader; returns the loader's numbers."""
    from app.database import SessionLocal
    from ingest.load import load_act
    from ingest.sectionize import SectionRecord
    from ingest.sources import Source

    source = Source(code=code, short_name=f"{code} Act", full_name=f"The {code} Act", year=2001, kind="act", pdf="x.pdf")
    record = SectionRecord(section_no="1", heading=heading, text=text, source_method=method, needs_review=review)
    with SessionLocal() as db:
        return load_act(db, source, [record])


def _row(code):
    from sqlalchemy import select

    from app.database import SessionLocal
    from app.models import LawAct, LawSection

    with SessionLocal() as db:
        return db.scalar(select(LawSection).join(LawAct, LawAct.id == LawSection.act_id).where(LawAct.code == code))


def _remove(code):
    from sqlalchemy import select

    from app.database import SessionLocal
    from app.models import LawAct

    with SessionLocal() as db:
        for act in db.scalars(select(LawAct).where(LawAct.code == code)):
            db.delete(act)
        db.commit()
    retrieval.invalidate()


def test_model_recovered_text_is_not_cited_until_a_person_approves_it(client):
    from ingest import review

    code = "zzreview"
    try:
        _load(code, "A seller must not charge more than the printed price of the packet.", "llm", True)
        assert [s for s in retrieval.load_sections_from_db() if s.act_code == code] == []     # not used yet
        assert review.main(["--list", "--act", code]) == 0
        assert review.main([code, "1", "--approve"]) == 0
        assert [s.section_no for s in retrieval.load_sections_from_db() if s.act_code == code] == ["1"]
        assert review.main([code, "99", "--approve"]) == 1                                    # unknown section
    finally:
        _remove(code)


def test_regex_sections_flagged_only_for_length_are_still_used(client):
    code = "zzshort"
    try:
        _load(code, "Omitted by an amendment of the Act.", "regex", True)
        assert [s.section_no for s in retrieval.load_sections_from_db() if s.act_code == code] == ["1"]
    finally:
        _remove(code)


def test_an_approved_model_section_stays_approved_when_loaded_again_unchanged(client):
    from ingest import review

    code = "zzstay"
    text = "A seller must not charge more than the printed price of the packet."
    try:
        _load(code, text, "llm", True)
        review.main([code, "1", "--approve"])
        again = _load(code, text, "llm", True)          # the model returns the same text on the next run
        assert again.unchanged == 1 and again.updated == 0 and _row(code).needs_review is False
        changed = _load(code, text + " It is an offence.", "llm", True)   # different text must be checked again
        assert changed.updated == 1 and _row(code).needs_review is True
    finally:
        _remove(code)


def test_citations_name_the_act_by_its_short_name(client):
    code = "zzname"
    try:
        _load(code, "A seller must not charge more than the printed price of the packet.", "regex", False)
        names = {s.act_name for s in retrieval.load_sections_from_db() if s.act_code == code}
        assert names == {f"{code} Act"}
    finally:
        _remove(code)


def test_questions_and_stored_sections_are_embedded_the_same_way():
    query = llm.embed_texts(["price above the printed maximum"])[0]      # the app's fake provider
    stored = FakeEmbedder().embed(["price above the printed maximum"])[0]  # what the loader stores
    assert len(query) == len(stored) == FakeEmbedder.dims and cosine(query, stored) > 0.99


def test_vectors_of_a_different_size_are_ignored_not_mixed():
    section = Section(1, 1, "x", "X Act", "1", "Price", "A seller must not charge more than the printed price", embedding=[0.1, 0.2, 0.3])
    index = Index([section])
    assert cosine([1.0, 2.0], [1.0, 2.0, 3.0]) == 0.0
    result = index.search(["printed price of the packet"], [[1.0, 0.0, 0.0, 0.0, 0.0]])   # 5 numbers vs 3 stored
    assert result.hits and result.hits[0].cosine is None and result.hits[0].bm25 > 0        # falls back to keywords
