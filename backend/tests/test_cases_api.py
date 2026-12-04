"""API tests for the case engine. They use the fake AI (conftest.py) and, where a test needs law
text, the clearly labelled DEMO law (the law_data fixture)."""
import io
import os
import uuid

from PIL import Image

PROBLEM = (
    "I bought a packet of biscuits from a local shop. The MRP printed on the packet is Rs 30 "
    "but the shopkeeper charged me Rs 40 and refused to correct the bill."
)


def _signup(client, name="Asha Verma"):
    email = f"{uuid.uuid4().hex[:8]}@example.com"
    r = client.post("/auth/signup", json={"name": name, "email": email, "password": "password123"})
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _png():
    buf = io.BytesIO()
    Image.new("RGB", (80, 60), "#cc9").save(buf, "PNG")
    return buf.getvalue()


def _new_case(client, h, problem=PROBLEM, language="en"):
    r = client.post("/cases", json={"problem": problem, "language": language}, headers=h)
    assert r.status_code == 201, r.text
    return r.json()


def _upload(client, h, case_id, name, data=None, mime="image/png"):
    return client.post(f"/cases/{case_id}/evidence", files={"file": (name, data or _png(), mime)}, headers=h)


def _ready_case(client, h):
    """A case with answers, a bill and a label, already analysed."""
    case = _new_case(client, h)
    cid = case["id"]
    client.post(f"/cases/{cid}/answers", json={"answers": {"parties.opposite_party": "Local Store", "dates.event": "10/11/2026"}}, headers=h)
    assert _upload(client, h, cid, "bill.png").status_code == 201
    assert _upload(client, h, cid, "label.png").status_code == 201
    r = client.post(f"/cases/{cid}/analyze", headers=h)
    assert r.status_code == 200, r.text
    return r.json()


# ---------- the basics ----------
def test_cases_need_login(client):
    for method, path in [("get", "/cases"), ("post", "/cases"), ("get", "/cases/1"), ("get", "/templates"), ("get", "/cases/1/filing-guide")]:
        assert getattr(client, method)(path).status_code == 401


def test_create_get_list_and_delete(client):
    h = _signup(client)
    case = _new_case(client, h)
    assert case["status"] == "intake" and case["language"] == "en" and case["problem"] == PROBLEM
    assert case["facts"]["category"] == "consumer_overcharge_mrp" and case["facts"]["amounts"]["paid"] == 40
    assert [q["id"] for q in case["questions"]] == ["parties.opposite_party", "dates.event"]
    assert case["evidence_hints"] and case["evidence"] == [] and case["analysis"] is None and case["draft_ids"] == []
    assert client.get(f"/cases/{case['id']}", headers=h).json()["id"] == case["id"]
    listed = client.get("/cases", headers=h).json()
    assert [c["id"] for c in listed] == [case["id"]] and set(listed[0]) == {"id", "title", "status", "updated_at"}
    assert client.delete(f"/cases/{case['id']}", headers=h).status_code == 204
    assert client.get(f"/cases/{case['id']}", headers=h).status_code == 404


def test_validation_and_hindi(client):
    h = _signup(client)
    assert client.post("/cases", json={"problem": "short", "language": "en"}, headers=h).status_code == 422
    assert client.post("/cases", json={"problem": PROBLEM, "language": "fr"}, headers=h).status_code == 422
    assert client.post("/cases", json={"problem": "x" * 4001, "language": "en"}, headers=h).status_code == 422
    hindi = _new_case(client, h, language="hi")
    assert hindi["language"] == "hi" and any("\u0900" <= ch <= "\u097f" for q in hindi["questions"] for ch in q["text"])


def test_a_case_belongs_to_its_owner(client):
    a, b = _signup(client), _signup(client)
    cid = _new_case(client, a)["id"]
    assert _upload(client, a, cid, "bill.png").status_code == 201
    eid = client.get(f"/cases/{cid}", headers=a).json()["evidence"][0]["id"]
    assert client.get("/cases", headers=b).json() == []
    for method, path in [
        ("get", f"/cases/{cid}"), ("delete", f"/cases/{cid}"), ("post", f"/cases/{cid}/analyze"),
        ("get", f"/cases/{cid}/filing-guide"), ("get", f"/cases/{cid}/evidence/{eid}/file"),
        ("delete", f"/cases/{cid}/evidence/{eid}"),
    ]:
        assert getattr(client, method)(path, headers=b).status_code == 404, path
    assert client.post(f"/cases/{cid}/answers", json={"answers": {}}, headers=b).status_code == 404
    assert _upload(client, b, cid, "bill.png").status_code == 404
    assert client.post(f"/cases/{cid}/draft", json={"template_id": "consumer_complaint"}, headers=b).status_code == 404
    assert client.get(f"/cases/{cid}", headers=a).status_code == 200


# ---------- questions and answers ----------
def test_answers_update_the_facts_and_remove_the_questions(client):
    h = _signup(client)
    cid = _new_case(client, h)["id"]
    r = client.post(f"/cases/{cid}/answers", json={"answers": {"parties.opposite_party": "Local Store", "dates.event": "10/11/2026"}}, headers=h)
    assert r.status_code == 200
    case = r.json()
    assert case["facts"]["parties"]["opposite_party"] == "Local Store" and case["facts"]["dates"]["event"] == "2026-11-10"
    assert case["questions"] == [] and "Local Store" in case["title"]


def test_bad_answers_are_422(client):
    h = _signup(client)
    cid = _new_case(client, h)["id"]
    for bad in ({"amounts.paid": "lots"}, {"dates.event": "someday"}, {"dates.event": "01/01/2999"}, {"not.a.question": "x"}):
        assert client.post(f"/cases/{cid}/answers", json={"answers": bad}, headers=h).status_code == 422, bad
    assert client.post(f"/cases/{cid}/answers", json={}, headers=h).status_code == 422


# ---------- evidence ----------
def test_evidence_upload_read_correct_download_and_delete(client):
    from app import config

    h = _signup(client)
    cid = _new_case(client, h)["id"]
    r = _upload(client, h, cid, "bill.png")
    assert r.status_code == 201, r.text
    ev = r.json()
    assert ev["status"] == "processed" and ev["kind"] == "photo" and ev["filename"] == "bill.png"
    assert ev["extracted"]["document_type"] == "bill" and ev["extracted"]["items"][0]["price_charged"] == 40
    assert client.get(f"/cases/{cid}", headers=h).json()["status"] == "evidence"

    # the person corrects what was read (numbers may arrive as text from the form)
    fixed = {"document_type": "bill", "fields": {"total": "45"}, "notes": "fixed",
             "items": [{"name": "Biscuits", "quantity": 1, "price_charged": "45", "mrp_printed": None}]}
    p = client.patch(f"/cases/{cid}/evidence/{ev['id']}", json={"extracted": fixed}, headers=h)
    assert p.status_code == 200 and p.json()["extracted"]["items"][0]["price_charged"] == 45
    assert client.patch(f"/cases/{cid}/evidence/{ev['id']}", json={"extracted": {**fixed, "document_type": "weird"}}, headers=h).status_code == 422
    bad_item = {**fixed, "items": [{"name": "x", "price_charged": "lots"}]}
    assert client.patch(f"/cases/{cid}/evidence/{ev['id']}", json={"extracted": bad_item}, headers=h).status_code == 422

    # the stored picture is a fresh JPEG, served only to its owner
    file = client.get(f"/cases/{cid}/evidence/{ev['id']}/file", headers=h)
    assert file.status_code == 200 and file.headers["content-type"] == "image/jpeg" and file.content[:3] == b"\xff\xd8\xff"
    assert client.get(f"/cases/{cid}/evidence/{ev['id']}/file").status_code == 401
    folder = os.path.join(config.UPLOAD_DIR, str(client.get("/auth/me", headers=h).json()["id"]), "cases", str(cid))
    assert len(os.listdir(folder)) == 1

    assert client.delete(f"/cases/{cid}/evidence/{ev['id']}", headers=h).status_code == 204
    assert client.get(f"/cases/{cid}", headers=h).json()["evidence"] == [] and not os.path.exists(folder)
    assert client.delete(f"/cases/{cid}/evidence/{ev['id']}", headers=h).status_code == 404


def test_evidence_rules(client, monkeypatch):
    from app import config
    from app.routers import cases

    h = _signup(client)
    cid = _new_case(client, h)["id"]
    assert _upload(client, h, cid, "notes.txt", b"just some text", "text/plain").status_code == 400
    assert _upload(client, h, cid, "fake.png", b"\xff\xd8\xff this is not an image", "image/png").status_code == 400
    assert _upload(client, h, cid, "renamed.png", b"%PDF-1.4 hello", "image/png").status_code == 201   # judged by content, kept as a PDF
    assert client.get(f"/cases/{cid}", headers=h).json()["evidence"][0]["kind"] == "pdf"
    monkeypatch.setattr(cases, "MAX_BYTES", 1024)
    assert _upload(client, h, cid, "big.png", b"%PDF-1.4 " + b"x" * 5000, "application/pdf").status_code == 413
    monkeypatch.setattr(config, "MAX_EVIDENCE_PER_CASE", 2)
    assert _upload(client, h, cid, "two.pdf", b"%PDF-1.4 two", "application/pdf").status_code == 201
    assert _upload(client, h, cid, "three.pdf", b"%PDF-1.4 three", "application/pdf").status_code == 400


def test_unreadable_proof_is_kept_as_failed(client, monkeypatch):
    from app.services import llm

    real = llm.generate_json

    def fail_on_proof(system, prompt, schema, images=None):
        if schema.__name__ == "EvidenceOut":
            raise llm.LLMError("down")
        return real(system, prompt, schema, images)

    h = _signup(client)
    cid = _new_case(client, h)["id"]
    monkeypatch.setattr(llm, "generate_json", fail_on_proof)
    r = _upload(client, h, cid, "bill.png")
    assert r.status_code == 201 and r.json()["status"] == "failed"


# ---------- analysis ----------
def test_analysis_without_law_data_abstains(client, no_law):
    h = _signup(client)
    cid = _new_case(client, h)["id"]
    a = client.post(f"/cases/{cid}/analyze", headers=h).json()["analysis"]
    assert a["can_proceed"] is False and a["abstained_reason"] and a["sections"] == []


def test_full_flow_analysis_draft_and_filing_guide(client, law_data):
    from app.database import SessionLocal
    from app.models import LawSection
    from sqlalchemy import select

    h = _signup(client)
    case = _ready_case(client, h)
    cid = case["id"]
    a = case["analysis"]
    assert case["status"] == "analysed" and a["can_proceed"] and a["sections"]
    with SessionLocal() as db:  # every cited section exists in the database
        for s in a["sections"]:
            row = db.scalar(select(LawSection).where(LawSection.act_id == s["act_id"], LawSection.section_no == s["section"]))
            assert row is not None and row.heading == s["heading"]
    checks = {c["id"]: c for c in a["verification"]}
    assert checks["price_vs_mrp"]["status"] == "supported" and checks["price_vs_mrp"]["evidence_id"]
    assert a["forum"]["verified"] is False and a["forum"]["portal_url"] == "https://e-jagriti.gov.in"
    assert a["limitation_note"] and a["disclaimer"] and a["recommended_documents"]

    templates = client.get("/templates", headers=h).json()
    assert {t["id"] for t in templates} >= {"consumer_complaint", "legal_notice_to_seller", "rti_application", "rti_first_appeal", "legal_metrology_complaint"}
    assert all(set(t) == {"id", "title", "draft_type", "description", "required_fields"} for t in templates)
    assert any("\u0900" <= ch <= "\u097f" for ch in client.get("/templates?language=hi", headers=h).json()[0]["title"])

    r = client.post(f"/cases/{cid}/draft", json={"template_id": "consumer_complaint", "overrides": {"address": "12 MG Road, Mathura"}}, headers=h)
    assert r.status_code == 201, r.text
    draft = r.json()
    assert draft["draft_type"] == "consumer_complaint" and draft["details"]["case_id"] == str(cid)
    assert "Asha Verma" in draft["content"] and "12 MG Road, Mathura" in draft["content"] and "Local Store" in draft["content"]
    assert "[__opposite_party_address__]" in draft["content"] and draft["details"]["missing"] == ["opposite_party_address"]
    assert "Annexure A" in draft["content"]
    assert client.get(f"/drafts/{draft['id']}", headers=h).json()["id"] == draft["id"]
    after = client.get(f"/cases/{cid}", headers=h).json()
    assert after["status"] == "drafted" and after["draft_ids"] == [draft["id"]]

    guide = client.get(f"/cases/{cid}/filing-guide", headers=h).json()
    assert guide["portal_name"] == "e-Jagriti" and guide["verified"] is False and len(guide["steps"]) >= 5 and guide["documents_to_upload"]


def test_draft_needs_a_successful_analysis_and_a_known_template(client, law_data):
    h = _signup(client)
    cid = _new_case(client, h)["id"]
    assert client.post(f"/cases/{cid}/draft", json={"template_id": "consumer_complaint"}, headers=h).status_code == 409
    client.post(f"/cases/{cid}/analyze", headers=h)
    assert client.post(f"/cases/{cid}/draft", json={"template_id": "no_such_template"}, headers=h).status_code == 422
    other = _new_case(client, h, "My neighbour makes a lot of noise every night and I cannot sleep.")
    a = client.post(f"/cases/{other['id']}/analyze", headers=h).json()["analysis"]
    assert a["can_proceed"] is False and a["recommended_documents"] == []
    assert client.post(f"/cases/{other['id']}/draft", json={"template_id": "consumer_complaint"}, headers=h).status_code == 409
    assert client.get(f"/cases/{other['id']}/filing-guide", headers=h).status_code == 404


def test_invented_law_is_dropped_and_the_case_abstains(client, law_data, monkeypatch):
    from app.services import fake_llm, llm

    h = _signup(client)
    cid = _new_case(client, h)["id"]
    monkeypatch.setattr(
        fake_llm, "respond",
        lambda name, system, prompt, images=None: {"picks": [{"candidate": 1, "quote": "words that are not in any section", "why_applies": "x", "confidence": "high"}]},
    )
    llm.clear_cache()
    a = client.post(f"/cases/{cid}/analyze", headers=h).json()["analysis"]
    assert a["can_proceed"] is False and a["sections"] == []


# ---------- limits and failures ----------
def test_ai_failure_is_a_502_and_saves_nothing(client, monkeypatch):
    from app.services import llm

    def down(*a, **k):
        raise llm.LLMError("down")

    h = _signup(client)
    monkeypatch.setattr(llm, "generate_json", down)
    assert client.post("/cases", json={"problem": PROBLEM, "language": "en"}, headers=h).status_code == 502
    assert client.get("/cases", headers=h).json() == []


def test_ai_calls_are_rate_limited_per_user(client, monkeypatch):
    from app import config

    monkeypatch.setattr(config, "AI_RATE_LIMIT_PER_HOUR", 2)
    h, other = _signup(client), _signup(client)
    for _ in range(2):
        assert client.post("/cases", json={"problem": PROBLEM, "language": "en"}, headers=h).status_code == 201
    blocked = client.post("/cases", json={"problem": PROBLEM, "language": "en"}, headers=h)
    assert blocked.status_code == 429 and "Retry-After" in blocked.headers
    assert client.get("/cases", headers=h).status_code == 200          # reading is not limited
    assert client.post("/cases", json={"problem": PROBLEM, "language": "en"}, headers=other).status_code == 201   # others are not affected


# ---------- the other endpoints that gained features ----------
def test_new_draft_types_work_in_the_draft_wizard_endpoint(client):
    h = _signup(client)
    r = client.post("/drafts/generate", json={"draft_type": "legal_notice_to_seller", "details": {"complainant_name": "Asha", "opposite_party": "ShopX"}}, headers=h)
    assert r.status_code == 201 and "NOTICE" in r.json()["content"] and "[__address__]" in r.json()["content"]
    assert client.post("/drafts/generate", json={"draft_type": "other", "details": {}}, headers=h).status_code == 422


def test_chat_uses_the_loaded_law_and_never_cites_what_it_cannot_check(client, law_data, monkeypatch):
    h = _signup(client)
    r = client.post("/chat/ask", json={"question": "Can a shop charge more than the maximum retail price printed on the packet?"}, headers=h)
    assert r.status_code == 200, r.text
    cites = r.json()["assistant_message"]["citations"]
    assert cites and cites[0]["act"].startswith("DEMO") and cites[0]["section"] and cites[0]["excerpt"]
    from app.services import fake_llm, llm

    monkeypatch.setattr(fake_llm, "respond", lambda *a, **k: {"answer": "Invented answer", "picks": [{"candidate": 1, "quote": "not in the law at all", "confidence": "high"}]})
    llm.clear_cache()
    r = client.post("/chat/ask", json={"question": "Can a shop charge more than the maximum retail price printed on the packet?"}, headers=h)
    msg = r.json()["assistant_message"]
    assert msg["citations"] == [] and "Invented" not in msg["text"]


def test_stats_export_and_account_deletion_include_cases(client):
    from app import config

    h = _signup(client)
    cid = _new_case(client, h)["id"]
    assert _upload(client, h, cid, "bill.png").status_code == 201
    assert client.get("/auth/me/stats", headers=h).json()["cases"] == 1
    exported = client.get("/auth/me/export", headers=h).json()
    assert len(exported["cases"]) == 1 and exported["cases"][0]["problem"] == PROBLEM
    assert exported["cases"][0]["evidence"][0]["filename"] == "bill.png"

    uid = client.get("/auth/me", headers=h).json()["id"]
    folder = os.path.join(config.UPLOAD_DIR, str(uid))
    assert os.path.isdir(os.path.join(folder, "cases", str(cid)))
    assert client.request("DELETE", "/auth/me", json={"password": "password123"}, headers=h).status_code == 204
    assert not os.path.exists(folder)   # the proof files and their folders are gone
