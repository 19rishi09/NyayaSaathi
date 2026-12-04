"""Tests for the Neon / PostgreSQL specific behaviour."""
import pytest
from sqlalchemy.exc import OperationalError

from app.dburl import clean_database_url, normalize_database_url, validate_database_url

NEON = "postgresql://neondb_owner:npg_abc123@ep-cool-name-123456.ap-southeast-1.aws.neon.tech/neondb?sslmode=require&channel_binding=require"


# ---------- connection string handling ----------
def test_clean_accepts_what_neon_shows():
    assert clean_database_url(NEON) == NEON
    assert clean_database_url(f"'{NEON}'") == NEON
    assert clean_database_url(f'"{NEON}"') == NEON
    assert clean_database_url(f"psql '{NEON}'") == NEON  # the whole command from the dashboard
    assert clean_database_url(f"  {NEON}  \n") == NEON


def test_validate_rejects_placeholders_sqlite_and_garbage():
    validate_database_url(NEON)  # fine
    for bad in [
        "postgresql://USER:PASSWORD@HOST/DBNAME?sslmode=require",
        "sqlite:///./nyayasaathi.db",
        "mysql://u:p@host/db",
        "just some text",
        "",
    ]:
        with pytest.raises(RuntimeError) as err:
            validate_database_url(bad)
        assert "Neon" in str(err.value) or "DATABASE_URL" in str(err.value)
    validate_database_url("sqlite:///x.db", allow_sqlite=True)  # only the tests may do this


def test_normalize_adds_driver_and_keeps_neon_options():
    out = normalize_database_url(NEON)
    assert out.startswith("postgresql+psycopg2://")
    assert "sslmode=require" in out and "channel_binding=require" in out
    assert normalize_database_url("postgres://u:p@h/db").startswith("postgresql+psycopg2://")


def test_normalize_adds_ssl_for_neon_hosts_only():
    no_ssl = "postgresql://u:p@ep-x-1.us-east-2.aws.neon.tech/neondb"
    assert normalize_database_url(no_ssl).endswith("sslmode=require")
    assert "sslmode=disable" in normalize_database_url(no_ssl + "?sslmode=disable")  # never overrides
    assert "sslmode" not in normalize_database_url("postgresql://u:p@localhost/db")  # local server untouched


def test_special_characters_in_password_survive():
    url = "postgresql://user:p%40ss%2Fw%2Bd@ep-x.neon.tech/db?sslmode=require"
    assert "p%40ss%2Fw%2Bd" in normalize_database_url(url)


# ---------- PostgreSQL refuses NUL characters: they must be cleaned, not crash ----------
def test_nul_characters_are_removed_everywhere(client):
    from tests.test_api import _signup

    _, headers = _signup(client, name="Bad\x00Name")
    r = client.post("/chat/ask", json={"question": "hello\x00 world"}, headers=headers)
    assert r.status_code == 200
    assert "\x00" not in r.json()["user_message"]["text"]
    d = client.post(
        "/drafts/generate", json={"draft_type": "rti", "details": {"subject": "a\x00b"}}, headers=headers
    )
    assert d.status_code == 201 and "\x00" not in d.json()["content"]
    assert client.get("/auth/me", headers=headers).json()["name"] == "BadName"


def test_hindi_and_emoji_round_trip(client):
    from tests.test_api import _signup

    _, headers = _signup(client)
    q = "नमस्ते 🙏 मुझे RTI के बारे में बताइए"
    chat = client.post("/chat/ask", json={"question": q}, headers=headers).json()
    assert client.get(f"/chats/{chat['chat_id']}", headers=headers).json()["messages"][0]["text"] == q


# ---------- health and failure behaviour ----------
def test_health_db(client):
    r = client.get("/health/db")
    assert r.status_code == 200 and r.json()["status"] == "ok"
    assert r.json()["database"] in ("postgresql", "sqlite")


def test_database_down_gives_clean_503_with_cors(client):
    from app.database import get_db
    from app.main import app

    def broken():
        raise OperationalError("SELECT 1", {}, Exception("connection refused"))
        yield  # pragma: no cover

    app.dependency_overrides[get_db] = broken
    try:
        r = client.get("/health/db", headers={"Origin": "http://localhost:5173"})
    finally:
        app.dependency_overrides.pop(get_db, None)
    assert r.status_code == 503
    assert "temporarily unavailable" in r.json()["detail"]
    # the browser must be allowed to READ this error (otherwise it shows a confusing CORS failure)
    assert r.headers.get("access-control-allow-origin") == "http://localhost:5173"


def test_startup_gives_readable_error_when_database_unreachable(monkeypatch):
    from app import main

    class Dead:
        def connect(self):
            raise OperationalError("SELECT 1", {}, Exception("could not translate host name"))

    monkeypatch.setattr(main, "engine", Dead())
    monkeypatch.setattr(main.time, "sleep", lambda s: None)
    with pytest.raises(RuntimeError) as err:
        main.init_database(attempts=2, delay=0)
    assert "DATABASE_URL" in str(err.value) and "could not translate host name" in str(err.value)
