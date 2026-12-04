"""Tests for how the API behaves when the AI code returns odd results or something crashes."""
import uuid

from fastapi.testclient import TestClient

PDF = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF\n"


def _signup(client):
    email = f"{uuid.uuid4().hex[:8]}@example.com"
    r = client.post("/auth/signup", json={"name": "Test User", "email": email, "password": "password123"})
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_ai_none_lists_are_treated_as_empty(client, monkeypatch):
    """If the AI code returns None for a list, nothing breaks and the user's lists keep working."""
    from app.services import ai_service

    monkeypatch.setattr(ai_service, "answer_question", lambda q, h=None: {"answer": "No source found.", "citations": None})
    monkeypatch.setattr(
        ai_service, "analyze_document", lambda p, n: {"summary": None, "flagged_clauses": None, "next_steps": None}
    )
    h = _signup(client)
    r = client.post("/chat/ask", json={"question": "something obscure"}, headers=h)
    assert r.status_code == 200 and r.json()["assistant_message"]["citations"] == []
    up = client.post("/documents/upload", files={"file": ("a.pdf", PDF, "application/pdf")}, headers=h)
    assert up.status_code == 201 and up.json()["flagged_clauses"] == [] and up.json()["next_steps"] == []
    # the list endpoints must still work afterwards
    assert client.get("/documents", headers=h).status_code == 200
    assert client.get("/chats", headers=h).status_code == 200


def test_malformed_ai_results_return_502_and_save_nothing(client, monkeypatch):
    from app.services import ai_service

    h = _signup(client)
    monkeypatch.setattr(ai_service, "answer_question", lambda q, h=None: {"text": "wrong key"})
    assert client.post("/chat/ask", json={"question": "will fail"}, headers=h).status_code == 502
    assert client.get("/chats", headers=h).json() == []

    monkeypatch.setattr(
        ai_service,
        "analyze_document",
        lambda p, n: {"summary": "x", "flagged_clauses": [{"clause": "c", "risk_level": "extreme", "reason": "r"}]},
    )
    r = client.post("/documents/upload", files={"file": ("a.pdf", PDF, "application/pdf")}, headers=h)
    assert r.status_code == 502 and client.get("/documents", headers=h).json() == []

    monkeypatch.setattr(ai_service, "generate_draft", lambda t, d: {"title": "only a title"})
    assert client.post("/drafts/generate", json={"draft_type": "rti", "details": {}}, headers=h).status_code == 502
    assert client.get("/drafts", headers=h).json() == []


def test_invalid_citation_shape_is_rejected(client, monkeypatch):
    from app.services import ai_service

    h = _signup(client)
    monkeypatch.setattr(
        ai_service, "answer_question", lambda q, h=None: {"answer": "ok", "citations": [{"act": "Only an act"}]}
    )
    assert client.post("/chat/ask", json={"question": "bad citation"}, headers=h).status_code == 502


def test_unexpected_crash_returns_json_with_cors_headers(client, monkeypatch):
    """A bug on the server must reach the browser as a readable 500, not as a CORS/network error."""
    from app.main import app
    from app.services import ai_service

    def boom(*a, **k):
        raise KeyError("unexpected")

    h = _signup(client)
    monkeypatch.setattr("app.routers.chat.ai_unavailable", boom)  # make the 502 wrapper itself crash
    monkeypatch.setattr(ai_service, "answer_question", lambda q, hist=None: (_ for _ in ()).throw(RuntimeError("x")))
    quiet = TestClient(app, raise_server_exceptions=False)
    ok_origin = quiet.post(
        "/chat/ask", json={"question": "crash please"}, headers={**h, "Origin": "http://localhost:5173"}
    )
    assert ok_origin.status_code == 500 and "detail" in ok_origin.json()
    assert ok_origin.headers.get("access-control-allow-origin") == "http://localhost:5173"
    evil = quiet.post("/chat/ask", json={"question": "crash please"}, headers={**h, "Origin": "https://evil.example.com"})
    assert evil.status_code == 500 and "access-control-allow-origin" not in evil.headers


def test_draft_language_hindi_and_english(client):
    h = _signup(client)
    fields = {"applicant_name": "Asha", "address": "Bareilly", "department": "PWD", "subject": "Road", "information_sought": "Status"}
    hi = client.post("/drafts/generate", json={"draft_type": "rti", "details": {**fields, "language": "hi"}}, headers=h)
    assert hi.status_code == 201 and "लोक सूचना अधिकारी" in hi.json()["content"] and "Asha" in hi.json()["content"]
    en = client.post("/drafts/generate", json={"draft_type": "rti", "details": {**fields, "language": "en"}}, headers=h)
    assert "Public Information Officer" in en.json()["content"]
    cc = client.post(
        "/drafts/generate",
        json={"draft_type": "consumer_complaint", "details": {"complainant_name": "Asha", "opposite_party": "ShopX", "language": "hi"}},
        headers=h,
    )
    assert cc.status_code == 201 and "उपभोक्ता शिकायत" in cc.json()["title"] and "ShopX" in cc.json()["content"]
    # missing fields show a placeholder in the right language
    blank = client.post("/drafts/generate", json={"draft_type": "consumer_complaint", "details": {"language": "hi"}}, headers=h)
    assert "[नाम]" in blank.json()["content"]
