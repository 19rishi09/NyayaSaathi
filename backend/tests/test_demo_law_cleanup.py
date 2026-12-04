"""The DEMO placeholder law must never sit beside real law, where a real answer could cite it."""
from sqlalchemy import select

from ingest.run import process_source
from ingest.seed_demo import DEMO_CODE, remove, remove_lawyers, seed, seed_lawyers
from tests.test_ingest_pipeline import build_act_pdf, db, make_source, opts, quiet, workspace  # noqa: F401  (fixtures)


def _demo_present(Session) -> bool:
    from app.models import LawAct

    with Session() as session:
        return session.scalar(select(LawAct).where(LawAct.code == DEMO_CODE)) is not None


def test_loading_a_real_act_removes_the_demo_law(workspace, make_source, db):  # noqa: F811
    with db() as session:
        seed(session)
    assert _demo_present(db)
    src = make_source()
    build_act_pdf(src.pdf_path)
    lines, say = quiet()
    out = process_source(src, opts(workspace), say, session_factory=db)
    assert out.status == "loaded"
    assert not _demo_present(db)
    assert any("removed the DEMO placeholder law" in line for line in lines)


def test_a_dry_run_leaves_the_demo_law_alone(workspace, make_source, db):  # noqa: F811
    with db() as session:
        seed(session)
    try:
        src = make_source()
        build_act_pdf(src.pdf_path)
        process_source(src, opts(workspace, dry_run=True), quiet()[1], session_factory=db)
        assert _demo_present(db)
    finally:
        with db() as session:
            remove(session)


def test_startup_removes_the_demo_law_when_a_real_provider_is_configured(db, monkeypatch):  # noqa: F811
    from app import config
    from app.main import remove_demo_law_unless_fake

    with db() as session:
        seed(session)
    try:
        monkeypatch.setattr(config, "LLM_PROVIDER", "fake")
        remove_demo_law_unless_fake()
        assert _demo_present(db)  # demo mode keeps it
        monkeypatch.setattr(config, "LLM_PROVIDER", "gemini")
        remove_demo_law_unless_fake()
        assert not _demo_present(db)
    finally:
        with db() as session:
            remove(session)


def test_startup_also_removes_the_fictional_demo_lawyers_when_a_real_provider_is_configured(db, monkeypatch):  # noqa: F811
    from app import config
    from app.main import remove_demo_law_unless_fake
    from app.models import Lawyer

    def demo_lawyers() -> int:
        with db() as session:
            return len(list(session.scalars(select(Lawyer).where(Lawyer.source == "demo"))))

    with db() as session:
        seed_lawyers(session)
    try:
        assert demo_lawyers() > 0
        monkeypatch.setattr(config, "LLM_PROVIDER", "fake")
        remove_demo_law_unless_fake()
        assert demo_lawyers() > 0  # demo mode keeps them
        monkeypatch.setattr(config, "LLM_PROVIDER", "gemini")
        remove_demo_law_unless_fake()
        assert demo_lawyers() == 0
    finally:
        with db() as session:
            remove_lawyers(session)
