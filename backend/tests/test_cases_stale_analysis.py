"""A changed case must not keep an analysis that was made for different facts or proof."""
import io
import uuid

from PIL import Image


def _signup(client):
    email = f"{uuid.uuid4().hex[:10]}@example.com"
    r = client.post("/auth/signup", json={"name": "Stale Tester", "email": email, "password": "password123"})
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _png():
    buf = io.BytesIO()
    Image.new("RGB", (300, 200), "white").save(buf, "PNG")
    return buf.getvalue()


def _analysed_case(client, h):
    case = client.post(
        "/cases", json={"problem": "The shop charged me Rs 120 for a bottle whose MRP is Rs 100", "language": "en"}, headers=h
    ).json()
    for name in ("bill.png", "label.png"):
        r = client.post(f"/cases/{case['id']}/evidence", files={"file": (name, _png(), "image/png")}, headers=h)
        assert r.status_code == 201, r.text
    done = client.post(f"/cases/{case['id']}/analyze", headers=h)
    assert done.status_code == 200 and done.json()["analysis"] is not None
    return case["id"]


def test_deleting_proof_clears_the_analysis_and_blocks_drafts(client, law_data):
    h = _signup(client)
    cid = _analysed_case(client, h)
    evidence = client.get(f"/cases/{cid}", headers=h).json()["evidence"]
    assert client.delete(f"/cases/{cid}/evidence/{evidence[0]['id']}", headers=h).status_code == 204
    after = client.get(f"/cases/{cid}", headers=h).json()
    assert after["analysis"] is None and after["status"] == "evidence"
    blocked = client.post(f"/cases/{cid}/draft", json={"template_id": "consumer_complaint"}, headers=h)
    assert blocked.status_code == 409


def test_deleting_the_last_proof_returns_to_intake(client):
    h = _signup(client)
    cid = _analysed_case(client, h)
    for e in client.get(f"/cases/{cid}", headers=h).json()["evidence"]:
        client.delete(f"/cases/{cid}/evidence/{e['id']}", headers=h)
    assert client.get(f"/cases/{cid}", headers=h).json()["status"] == "intake"


def test_adding_or_correcting_proof_clears_the_analysis(client):
    h = _signup(client)
    cid = _analysed_case(client, h)
    r = client.post(f"/cases/{cid}/evidence", files={"file": ("extra.png", _png(), "image/png")}, headers=h)
    assert r.status_code == 201
    assert client.get(f"/cases/{cid}", headers=h).json()["analysis"] is None

    client.post(f"/cases/{cid}/analyze", headers=h)
    ev = client.get(f"/cases/{cid}", headers=h).json()["evidence"][0]
    same = client.patch(f"/cases/{cid}/evidence/{ev['id']}", json={"extracted": ev["extracted"]}, headers=h)
    assert same.status_code == 200
    assert client.get(f"/cases/{cid}", headers=h).json()["analysis"] is not None  # nothing really changed

    changed = dict(ev["extracted"], notes="I corrected this by hand")
    assert client.patch(f"/cases/{cid}/evidence/{ev['id']}", json={"extracted": changed}, headers=h).status_code == 200
    assert client.get(f"/cases/{cid}", headers=h).json()["analysis"] is None


def test_changing_the_facts_clears_the_analysis_but_an_empty_answer_does_not(client):
    h = _signup(client)
    cid = _analysed_case(client, h)
    assert client.post(f"/cases/{cid}/answers", json={"answers": {}}, headers=h).status_code == 200
    assert client.get(f"/cases/{cid}", headers=h).json()["analysis"] is not None
    questions = client.get(f"/cases/{cid}", headers=h).json()["questions"]
    if questions:  # only when the case still has an open question
        q = questions[0]
        value = "2026-11-01" if "date" in q["field"] else "Sharma General Store"
        assert client.post(f"/cases/{cid}/answers", json={"answers": {q["id"]: value}}, headers=h).status_code == 200
        assert client.get(f"/cases/{cid}", headers=h).json()["analysis"] is None


def test_existing_drafts_stay_listed_after_the_analysis_is_cleared(client, law_data):
    h = _signup(client)
    cid = _analysed_case(client, h)
    draft = client.post(f"/cases/{cid}/draft", json={"template_id": "consumer_complaint"}, headers=h)
    assert draft.status_code == 201, draft.text
    ev = client.get(f"/cases/{cid}", headers=h).json()["evidence"][0]
    client.delete(f"/cases/{cid}/evidence/{ev['id']}", headers=h)
    after = client.get(f"/cases/{cid}", headers=h).json()
    assert after["analysis"] is None and after["draft_ids"] == [draft.json()["id"]]
    assert client.get(f"/drafts/{draft.json()['id']}", headers=h).status_code == 200


def test_missing_ai_settings_give_a_clear_setup_message(client, monkeypatch):
    from app import config

    monkeypatch.setattr(config, "LLM_PROVIDER", "gemini")
    monkeypatch.setattr(config, "GEMINI_API_KEY", "")
    h = _signup(client)
    r = client.post("/cases", json={"problem": "The shop charged me Rs 120 for a bottle", "language": "en"}, headers=h)
    assert r.status_code == 503 and "not set up" in r.json()["detail"]
