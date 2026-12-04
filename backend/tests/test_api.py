import uuid

PDF = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF\n"


def _signup(client, name="Test User"):
    email = f"{uuid.uuid4().hex[:8]}@example.com"
    r = client.post("/auth/signup", json={"name": name, "email": email, "password": "password123"})
    assert r.status_code == 201, r.text
    data = r.json()
    return email, {"Authorization": f"Bearer {data['access_token']}"}


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_signup_login_me(client):
    email, headers = _signup(client)
    r = client.post("/auth/login", json={"email": email, "password": "password123"})
    assert r.status_code == 200 and r.json()["user"]["email"] == email
    me = client.get("/auth/me", headers=headers)
    assert me.status_code == 200 and me.json()["email"] == email
    assert "password" not in me.text


def test_signup_validation_and_duplicates(client):
    email, _ = _signup(client)
    dup = client.post("/auth/signup", json={"name": "X Y", "email": email.upper(), "password": "password123"})
    assert dup.status_code == 409
    assert client.post("/auth/signup", json={"name": "X Y", "email": "bad", "password": "password123"}).status_code == 422
    assert client.post("/auth/signup", json={"name": "X Y", "email": "a@b.com", "password": "short"}).status_code == 422


def test_wrong_password_and_unknown_email(client):
    email, _ = _signup(client)
    assert client.post("/auth/login", json={"email": email, "password": "wrongpass"}).status_code == 401
    assert client.post("/auth/login", json={"email": "nobody@example.com", "password": "password123"}).status_code == 401


def test_swagger_form_login(client):
    email, _ = _signup(client)
    r = client.post("/auth/token", data={"username": email, "password": "password123"})
    assert r.status_code == 200 and r.json()["token_type"] == "bearer"


def test_protected_routes_need_token(client):
    for path in ["/auth/me", "/chats", "/documents", "/drafts"]:
        assert client.get(path).status_code == 401
    assert client.get("/auth/me", headers={"Authorization": "Bearer garbage"}).status_code == 401


def test_chat_flow(client):
    _, h = _signup(client)
    r = client.post("/chat/ask", json={"question": "Mera refund nahi mil raha, kya karun?"}, headers=h)
    assert r.status_code == 200, r.text
    d = r.json()
    cid = d["chat_id"]
    assert d["user_message"]["role"] == "user" and d["assistant_message"]["role"] == "assistant"
    assert d["assistant_message"]["citations"][0]["act"]
    r2 = client.post("/chat/ask", json={"chat_id": cid, "question": "And the time limit?"}, headers=h)
    assert r2.status_code == 200 and r2.json()["chat_id"] == cid
    detail = client.get(f"/chats/{cid}", headers=h).json()
    assert [m["role"] for m in detail["messages"]] == ["user", "assistant", "user", "assistant"]
    assert len(client.get("/chats", headers=h).json()) == 1
    assert client.patch(f"/chats/{cid}", json={"title": "Refund issue"}, headers=h).json()["title"] == "Refund issue"
    assert client.delete(f"/chats/{cid}", headers=h).status_code == 204
    assert client.get(f"/chats/{cid}", headers=h).status_code == 404


def test_users_cannot_see_each_others_data(client):
    _, a = _signup(client)
    _, b = _signup(client)
    cid = client.post("/chat/ask", json={"question": "private question"}, headers=a).json()["chat_id"]
    assert client.get(f"/chats/{cid}", headers=b).status_code == 404
    assert client.delete(f"/chats/{cid}", headers=b).status_code == 404
    assert client.post("/chat/ask", json={"chat_id": cid, "question": "hack"}, headers=b).status_code == 404
    assert client.get("/chats", headers=b).json() == []


def test_documents(client):
    _, h = _signup(client)
    ok = client.post("/documents/upload", files={"file": ("notice.pdf", PDF, "application/pdf")}, headers=h)
    assert ok.status_code == 201, ok.text
    doc = ok.json()
    assert doc["summary"] and doc["flagged_clauses"][0]["risk_level"] in ("low", "medium", "high")
    assert client.get(f"/documents/{doc['id']}", headers=h).status_code == 200
    assert len(client.get("/documents", headers=h).json()) == 1
    bad_ext = client.post("/documents/upload", files={"file": ("a.txt", b"hello", "text/plain")}, headers=h)
    assert bad_ext.status_code == 400
    fake = client.post("/documents/upload", files={"file": ("a.pdf", b"not a pdf", "application/pdf")}, headers=h)
    assert fake.status_code == 400
    assert client.delete(f"/documents/{doc['id']}", headers=h).status_code == 204
    assert client.get(f"/documents/{doc['id']}", headers=h).status_code == 404


def test_drafts(client):
    _, h = _signup(client)
    r = client.post(
        "/drafts/generate",
        json={"draft_type": "rti", "details": {"applicant_name": "Asha", "department": "PWD", "subject": "Road repair",
                                               "information_sought": "Status of my complaint"}},
        headers=h,
    )
    assert r.status_code == 201, r.text
    d = r.json()
    assert "Asha" in d["content"] and "PWD" in d["content"]
    upd = client.put(f"/drafts/{d['id']}", json={"content": "edited text"}, headers=h)
    assert upd.json()["content"] == "edited text"
    c = client.post("/drafts/generate", json={"draft_type": "consumer_complaint", "details": {"opposite_party": "ShopX"}}, headers=h)
    assert c.status_code == 201 and "ShopX" in c.json()["content"]
    assert client.post("/drafts/generate", json={"draft_type": "other", "details": {}}, headers=h).status_code == 422
    assert len(client.get("/drafts", headers=h).json()) == 2
    assert client.delete(f"/drafts/{d['id']}", headers=h).status_code == 204


def test_cors_allows_only_configured_origins(client):
    for origin in ["http://localhost:5173", "http://127.0.0.1:5173"]:
        r = client.options("/auth/login", headers={"Origin": origin, "Access-Control-Request-Method": "POST",
                                                   "Access-Control-Request-Headers": "content-type,authorization"})
        assert r.headers.get("access-control-allow-origin") == origin, origin
    for bad in ["https://evil.example.com", "https://my-app.lovable.app"]:
        r = client.options("/auth/login", headers={"Origin": bad, "Access-Control-Request-Method": "POST"})
        assert "access-control-allow-origin" not in r.headers, bad


# ---------- regression tests for hardening fixes ----------
def test_timestamps_are_timezone_aware(client):
    _, headers = _signup(client)
    r = client.get("/auth/me", headers=headers)
    assert r.json()["created_at"].endswith(("Z", "+00:00"))


def test_blank_values_rejected(client):
    _, headers = _signup(client)
    chat_id = client.post("/chat/ask", json={"question": "hello there"}, headers=headers).json()["chat_id"]
    assert client.patch(f"/chats/{chat_id}", json={"title": "   "}, headers=headers).status_code == 422
    draft = client.post("/drafts/generate", json={"draft_type": "rti", "details": {}}, headers=headers).json()
    assert client.put(f"/drafts/{draft['id']}", json={"content": "   "}, headers=headers).status_code == 422
    assert client.put(f"/drafts/{draft['id']}", json={"title": " "}, headers=headers).status_code == 422


def test_oversized_draft_details_rejected(client):
    _, headers = _signup(client)
    big = {"draft_type": "rti", "details": {"information_sought": "x" * 6000}}
    assert client.post("/drafts/generate", json=big, headers=headers).status_code == 422


def test_long_filename_is_shortened(client):
    _, headers = _signup(client)
    r = client.post("/documents/upload", files={"file": ("a" * 300 + ".pdf", PDF, "application/pdf")}, headers=headers)
    assert r.status_code == 201 and len(r.json()["filename"]) <= 255


def test_ai_failure_returns_502_and_saves_nothing(client, monkeypatch):
    from app.services import ai_service

    _, headers = _signup(client)

    def boom(*a, **k):
        raise RuntimeError("llm down")

    monkeypatch.setattr(ai_service, "answer_question", boom)
    assert client.post("/chat/ask", json={"question": "will this fail"}, headers=headers).status_code == 502
    assert client.get("/chats", headers=headers).json() == []  # the question was not half-saved


# ---------- second audit round ----------
def test_rename_does_not_reorder_history(client):
    _, headers = _signup(client)
    first = client.post("/chat/ask", json={"question": "first question"}, headers=headers).json()["chat_id"]
    client.post("/chat/ask", json={"question": "second question"}, headers=headers)
    assert [c["title"] for c in client.get("/chats", headers=headers).json()][0] == "second question"
    client.patch(f"/chats/{first}", json={"title": "renamed old chat"}, headers=headers)
    assert [c["title"] for c in client.get("/chats", headers=headers).json()][0] == "second question"


def test_new_messages_move_chat_to_top(client):
    _, headers = _signup(client)
    first = client.post("/chat/ask", json={"question": "first question"}, headers=headers).json()["chat_id"]
    client.post("/chat/ask", json={"question": "second question"}, headers=headers)
    client.post("/chat/ask", json={"question": "back to the first", "chat_id": first}, headers=headers)
    assert client.get("/chats", headers=headers).json()[0]["id"] == first


def test_login_is_rate_limited_and_resets_on_success(client):
    email, headers = _signup(client)
    for _ in range(8):
        assert client.post("/auth/login", json={"email": email, "password": "wrong-password"}).status_code == 401
    r = client.post("/auth/login", json={"email": email, "password": "wrong-password"})
    assert r.status_code == 429 and "Retry-After" in r.headers
    # even the right password is blocked while the lock is active
    assert client.post("/auth/login", json={"email": email, "password": "password123"}).status_code == 429


def test_successful_login_clears_failed_attempts(client):
    email, _ = _signup(client)
    for _ in range(5):
        client.post("/auth/login", json={"email": email, "password": "wrong-password"})
    assert client.post("/auth/login", json={"email": email, "password": "password123"}).status_code == 200
    for _ in range(5):  # counter was reset, so 5 more failures are still fine
        assert client.post("/auth/login", json={"email": email, "password": "wrong-password"}).status_code == 401


def test_token_without_expiry_is_rejected(client):
    import jwt as pyjwt

    from app import config

    _, headers = _signup(client)
    me = client.get("/auth/me", headers=headers).json()
    forged = pyjwt.encode({"sub": str(me["id"])}, config.SECRET_KEY, algorithm=config.JWT_ALGORITHM)
    assert client.get("/auth/me", headers={"Authorization": f"Bearer {forged}"}).status_code == 401


def test_list_limit_parameter(client):
    _, headers = _signup(client)
    for i in range(3):
        client.post("/drafts/generate", json={"draft_type": "rti", "details": {"subject": f"s{i}"}}, headers=headers)
    assert len(client.get("/drafts?limit=2", headers=headers).json()) == 2
    assert client.get("/drafts?limit=0", headers=headers).status_code == 422


def test_oversized_upload_is_rejected(client, monkeypatch):
    from app.routers import documents

    monkeypatch.setattr(documents, "MAX_BYTES", 1024)
    _, headers = _signup(client)
    big = b"%PDF-1.4\n" + b"x" * 5000
    r = client.post("/documents/upload", files={"file": ("big.pdf", big, "application/pdf")}, headers=headers)
    assert r.status_code == 413
