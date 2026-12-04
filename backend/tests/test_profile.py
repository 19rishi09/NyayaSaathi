"""Profile features: update name, change password, stats, export, delete account."""
import os
import uuid

import jwt

PDF = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF\n"


def _signup(client, password="password123"):
    email = f"{uuid.uuid4().hex[:10]}@example.com"
    r = client.post("/auth/signup", json={"name": "Asha Verma", "email": email, "password": password})
    assert r.status_code == 201, r.text
    data = r.json()
    return email, {"Authorization": f"Bearer {data['access_token']}"}


def test_update_name(client):
    _, h = _signup(client)
    r = client.patch("/auth/me", json={"name": "  Asha   Kumari  Verma "}, headers=h)
    assert r.status_code == 200 and r.json()["name"] == "Asha Kumari Verma"
    assert client.get("/auth/me", headers=h).json()["name"] == "Asha Kumari Verma"
    assert client.patch("/auth/me", json={"name": "A"}, headers=h).status_code == 422
    assert client.patch("/auth/me", json={"name": "   "}, headers=h).status_code == 422
    assert client.patch("/auth/me", json={"name": "Valid Name"}).status_code == 401
    # the email cannot be changed through this endpoint
    r = client.patch("/auth/me", json={"name": "Valid Name", "email": "other@example.com"}, headers=h)
    assert r.json()["email"] != "other@example.com"


def test_change_password_signs_out_other_sessions(client):
    email, old = _signup(client)
    r = client.post(
        "/auth/change-password", json={"current_password": "password123", "new_password": "brandnew456"}, headers=old
    )
    assert r.status_code == 200, r.text
    new = {"Authorization": f"Bearer {r.json()['access_token']}"}
    assert client.get("/auth/me", headers=new).status_code == 200  # this device stays signed in
    assert client.get("/auth/me", headers=old).status_code == 401  # every older session is signed out
    assert client.post("/auth/login", json={"email": email, "password": "brandnew456"}).status_code == 200
    assert client.post("/auth/login", json={"email": email, "password": "password123"}).status_code == 401


def test_change_password_rules(client):
    _, h = _signup(client)

    def change(current, new):
        return client.post("/auth/change-password", json={"current_password": current, "new_password": new}, headers=h)

    wrong = change("not-my-password", "brandnew456")
    # 400, not 401: the website treats 401 as "session expired" and would log the user out
    assert wrong.status_code == 400 and "ncorrect" in wrong.json()["detail"]
    assert change("password123", "password123").status_code == 400  # must be different
    assert change("password123", "short").status_code == 422
    assert change("password123", "पासवर्ड" * 6).status_code == 422  # more than 72 bytes
    assert client.get("/auth/me", headers=h).status_code == 200  # nothing above changed the session


def test_change_password_is_rate_limited(client):
    _, h = _signup(client)
    codes = [
        client.post(
            "/auth/change-password", json={"current_password": f"wrong-guess-{i}", "new_password": "brandnew456"}, headers=h
        ).status_code
        for i in range(10)
    ]
    assert codes[:8] == [400] * 8 and codes[8] == 429


def test_old_style_token_without_password_marker_is_rejected(client):
    from app import config

    email, h = _signup(client)
    me = client.get("/auth/me", headers=h).json()
    forged = jwt.encode({"sub": str(me["id"]), "exp": 4102444800}, config.SECRET_KEY, algorithm=config.JWT_ALGORITHM)
    assert client.get("/auth/me", headers={"Authorization": f"Bearer {forged}"}).status_code == 401


def test_stats_and_export(client):
    _, h = _signup(client)
    assert client.get("/auth/me/stats", headers=h).json() == {"chats": 0, "messages": 0, "documents": 0, "drafts": 0, "cases": 0}
    client.post("/chat/ask", json={"question": "first question"}, headers=h)
    client.post("/chat/ask", json={"question": "second question"}, headers=h)
    client.post("/documents/upload", files={"file": ("a.pdf", PDF, "application/pdf")}, headers=h)
    client.post("/drafts/generate", json={"draft_type": "rti", "details": {"subject": "Roads"}}, headers=h)
    assert client.get("/auth/me/stats", headers=h).json() == {"chats": 2, "messages": 4, "documents": 1, "drafts": 1, "cases": 0}

    r = client.get("/auth/me/export", headers=h)
    assert r.status_code == 200 and "attachment" in r.headers["content-disposition"]
    data = r.json()
    assert data["account"]["name"] == "Asha Verma" and "password" not in r.text
    assert len(data["chats"]) == 2 and len(data["chats"][0]["messages"]) == 2
    assert data["documents"][0]["filename"] == "a.pdf" and data["drafts"][0]["type"] == "rti"
    assert client.get("/auth/me/stats").status_code == 401 and client.get("/auth/me/export").status_code == 401


def test_stats_and_export_only_include_my_data(client):
    _, a = _signup(client)
    _, b = _signup(client)
    client.post("/chat/ask", json={"question": "only mine"}, headers=a)
    assert client.get("/auth/me/stats", headers=b).json()["chats"] == 0
    assert client.get("/auth/me/export", headers=b).json()["chats"] == []


def test_delete_account(client):
    from app import config

    email, h = _signup(client)
    _, other = _signup(client)
    client.post("/chat/ask", json={"question": "to be deleted"}, headers=h)
    client.post("/drafts/generate", json={"draft_type": "rti", "details": {}}, headers=h)
    doc = client.post("/documents/upload", files={"file": ("a.pdf", PDF, "application/pdf")}, headers=h).json()
    uid = client.get("/auth/me", headers=h).json()["id"]
    stored = os.path.join(config.UPLOAD_DIR, str(uid))
    assert os.path.isdir(stored) and os.listdir(stored)
    client.post("/chat/ask", json={"question": "someone else's chat"}, headers=other)

    wrong = client.request("DELETE", "/auth/me", json={"password": "nope-nope"}, headers=h)
    assert wrong.status_code == 400 and client.get("/auth/me", headers=h).status_code == 200  # not deleted, still signed in

    ok = client.request("DELETE", "/auth/me", json={"password": "password123"}, headers=h)
    assert ok.status_code == 204
    assert client.get("/auth/me", headers=h).status_code == 401
    assert client.post("/auth/login", json={"email": email, "password": "password123"}).status_code == 401
    assert not os.path.exists(stored)  # uploaded files are removed too
    assert client.get(f"/documents/{doc['id']}", headers=other).status_code == 404
    assert client.get("/auth/me/stats", headers=other).json()["chats"] == 1  # other users are untouched
    # the same email can be used to sign up again
    again = client.post("/auth/signup", json={"name": "Asha Again", "email": email, "password": "password123"})
    assert again.status_code == 201
