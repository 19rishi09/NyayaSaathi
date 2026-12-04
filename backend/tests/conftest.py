import os
import tempfile

# By default tests use a throw-away SQLite file, so they never touch your real Neon database.
# To run them against Postgres instead, set TEST_DATABASE_URL to a SEPARATE database (for example a
# Neon branch called "test"). The tests only add data (unique emails); they never delete tables.
_tmp = tempfile.mkdtemp()
os.environ["DATABASE_URL"] = os.getenv("TEST_DATABASE_URL") or f"sqlite:///{_tmp}/test.db"
os.environ["NYAYA_ALLOW_SQLITE"] = "1"
os.environ["SECRET_KEY"] = "test-secret-key-for-tests-only-0123456789"
os.environ["UPLOAD_DIR"] = os.path.join(_tmp, "uploads")
os.environ["LLM_PROVIDER"] = "fake"  # tests never call a real AI

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture()
def law_data(client, monkeypatch):
    """Loads the DEMO law for one test and removes it afterwards. While the test runs, search sees ONLY the demo
    sections, so it does not matter whether other tests left other Acts in the shared test database."""
    from app.database import SessionLocal
    from app.services import retrieval
    from ingest.seed_demo import DEMO_CODE, remove, seed

    with SessionLocal() as db:
        seed(db)
    real = retrieval.load_sections_from_db
    monkeypatch.setattr(retrieval, "load_sections_from_db", lambda: [s for s in real() if s.act_code == DEMO_CODE])
    retrieval.invalidate()
    yield
    with SessionLocal() as db:
        remove(db)
    retrieval.invalidate()


@pytest.fixture()
def no_law(client, monkeypatch):
    """For one test, search sees no law at all (as before any Act has been loaded)."""
    from app.services import retrieval

    monkeypatch.setattr(retrieval, "load_sections_from_db", lambda: [])
    retrieval.invalidate()
    yield
    retrieval.invalidate()
