"""Tests for the case engine's logic. They need no network and no running server:
the AI is the deterministic "fake" provider (set in conftest.py)."""
import io

import pytest

from app.services import case_engine as engine
from app.services import fake_llm, llm, templates, uploads, verification
from app.services.case_schemas import PickOut
from app.services.parsing import parse_amount, parse_date
from app.services.retrieval import Hit, Index, Section
from ingest.seed_demo import DEMO_NAME, DEMO_SECTIONS, MARK

PROBLEM = (
    "I bought a packet of biscuits from a local shop. The MRP printed on the packet is Rs 30 "
    "but the shopkeeper charged me Rs 40 and refused to correct the bill."
)


def demo_index() -> Index:
    return Index([
        Section(i + 1, 1, "demo", DEMO_NAME, number, heading, f"{MARK} {text}")
        for i, (number, heading, text) in enumerate(DEMO_SECTIONS)
    ])


def evidence_pair():
    bill = {"id": 1, "filename": "bill.png", "status": "processed", "extracted": {
        "document_type": "bill", "fields": {"total": "40", "date": "10/11/2026"},
        "items": [{"name": "Biscuits", "quantity": 1, "price_charged": 40, "mrp_printed": None}], "notes": ""}}
    label = {"id": 2, "filename": "label.png", "status": "processed", "extracted": {
        "document_type": "product_label", "fields": {},
        "items": [{"name": "Biscuits 200 g", "quantity": None, "price_charged": None, "mrp_printed": 30}], "notes": ""}}
    return [bill, label]


# ---------- parsing ----------
def test_parse_amount_and_date():
    assert parse_amount("₹1,299.50") == 1299.5 and parse_amount("Rs. 40/-") == 40 and parse_amount("४०") == 40
    assert parse_amount("abc") is None and parse_amount(-3) is None and parse_amount(True) is None
    assert parse_date("12/11/2026") == "2026-11-12" and parse_date("12th Nov 2026") == "2026-11-12"
    assert parse_date("31/02/2026") is None and parse_date("garbage") is None


# ---------- verification ----------
def test_overcharge_is_supported_when_bill_is_above_label_mrp():
    facts = {"category": "consumer_overcharge_mrp", "amounts": {"paid": 40}, "dates": {"event": "2026-11-10"}}
    checks = {c["id"]: c for c in verification.verify_claim(facts, evidence_pair(), "en")}
    assert checks["price_vs_mrp"]["status"] == "supported" and checks["price_vs_mrp"]["evidence_id"] == 1
    assert "₹10" in checks["price_vs_mrp"]["detail"]
    assert checks["amount_vs_bill"]["status"] == "supported"
    assert checks["date_vs_bill"]["status"] == "supported"
    assert checks["evidence_bill"]["status"] == "supported" and checks["evidence_product_label"]["status"] == "supported"


def test_price_not_above_mrp_is_contradicted():
    ev = evidence_pair()
    ev[0]["extracted"]["items"][0]["price_charged"] = 30
    facts = {"category": "consumer_overcharge_mrp", "amounts": {"paid": None}, "dates": {}}
    check = [c for c in verification.verify_claim(facts, ev, "en") if c["id"] == "price_vs_mrp"][0]
    assert check["status"] == "contradicted"


def test_amount_and_date_mismatch_are_contradicted_and_missing_proof_is_unverified():
    facts = {"category": "consumer_overcharge_mrp", "amounts": {"paid": 55}, "dates": {"event": "2026-10-01"}}
    checks = {c["id"]: c for c in verification.verify_claim(facts, evidence_pair(), "en")}
    assert checks["amount_vs_bill"]["status"] == "contradicted" and checks["date_vs_bill"]["status"] == "contradicted"
    none = {c["id"]: c for c in verification.verify_claim(facts, [], "en")}
    assert none["price_vs_mrp"]["status"] == "unverified" and none["evidence_bill"]["status"] == "unverified"


def test_verification_ignores_failed_files_and_speaks_hindi():
    ev = evidence_pair()
    ev[0]["status"] = "failed"
    facts = {"category": "consumer_overcharge_mrp", "amounts": {}, "dates": {}}
    checks = verification.verify_claim(facts, ev, "hi")
    assert [c for c in checks if c["id"] == "price_vs_mrp"][0]["status"] == "unverified"
    assert any("\u0900" <= ch <= "\u097f" for c in checks for ch in c["detail"])


# ---------- retrieval ----------
def test_keyword_search_finds_the_right_section_and_says_when_nothing_matches():
    index = demo_index()
    top = index.search(["selling above the maximum retail price"]).hits[0].section
    assert top.section_no == "1"
    assert index.search(["zebra astronomy telescope"]).no_good_match
    assert index.search(["information request reply"]).hits[0].section.section_no == "5"


def test_vector_search_can_rank_by_meaning_and_fusion_combines_both():
    index = demo_index()
    for section in index.sections:
        section.embedding = fake_llm.embed(f"{section.heading}\n{section.text}")
    result = index.search(["refund"], [fake_llm.embed("refund of the price paid")])
    assert result.hits[0].section.section_no == "2" and not result.no_good_match


# ---------- templates ----------
def test_templates_are_listed_in_both_languages():
    english = {t["id"]: t for t in templates.list_templates("en")}
    assert set(english) == {"consumer_complaint", "legal_notice_to_seller", "rti_application", "rti_first_appeal", "legal_metrology_complaint"}
    hindi = templates.public_template(templates.get_template("consumer_complaint"), "hi")
    assert any("\u0900" <= ch <= "\u097f" for ch in hindi["title"])
    for tpl in english.values():
        assert tpl["required_fields"] and all(f["type"] in ("text", "textarea", "date", "number") for f in tpl["required_fields"])


def test_missing_values_stay_visible_as_placeholders():
    tpl = templates.get_template("consumer_complaint")
    values, missing = templates.resolve_values(tpl, {"parties": {"opposite_party": "ShopX"}}, {})
    content, left = templates.render(tpl, "en", values, {"facts_narrative": "Story.", "grounds": "", "annexure_list": "None", "relief": "R"})
    assert "ShopX" in content and "[__address__]" in content and "[__grounds__]" in content
    assert "address" in missing and "address" in left and "grounds" in left


# ---------- facts, questions, answers ----------
def test_facts_for_the_mrp_scenario():
    facts, queries = engine.extract_facts(PROBLEM, "en")
    assert facts["category"] == "consumer_overcharge_mrp" and facts["amounts"]["paid"] == 40
    assert 1 <= len(queries) <= 3
    ids = [q["id"] for q in engine.missing_questions(facts, "en")]
    assert ids == ["parties.opposite_party", "dates.event"]


def test_answers_fill_facts_and_bad_answers_are_refused():
    facts, _ = engine.extract_facts(PROBLEM, "en")
    updated = engine.apply_answers(facts, {"parties.opposite_party": "Local Store", "dates.event": "10/11/2026"})
    assert updated["parties"]["opposite_party"] == "Local Store" and updated["dates"]["event"] == "2026-11-10"
    assert engine.missing_questions(updated, "en") == []
    for bad in ({"amounts.paid": "lots"}, {"dates.event": "yesterday-ish"}, {"dates.event": "01/01/2999"}, {"made.up": "x"}):
        with pytest.raises(engine.AnswerError):
            engine.apply_answers(facts, bad)


def test_unknown_category_becomes_other_and_junk_is_cleaned():
    from app.services.case_schemas import FactsOut

    raw = FactsOut(category="made_up", summary="  hello   world ", amount_paid="₹1,200", event_date="2999-01-01",
                   extra={"Product Name!": "Biscuits", "": "x"})
    facts = engine.normalize_facts(raw, "p")
    assert facts["category"] == "other" and facts["summary"] == "hello world"
    assert facts["amounts"]["paid"] == 1200 and facts["dates"]["event"] is None
    assert facts["extra"] == {"product_name": "Biscuits"}


# ---------- evidence ----------
def test_evidence_reading_with_the_fake_provider():
    status, bill = engine.read_evidence(b"x", "image/png", "bill.png", "en")
    _, label = engine.read_evidence(b"x", "image/png", "label.png", "en")
    _, other = engine.read_evidence(b"x", "image/png", "holiday.png", "en")
    assert status == "processed" and bill["document_type"] == "bill" and bill["items"][0]["price_charged"] == 40
    assert label["document_type"] == "product_label" and label["items"][0]["mrp_printed"] == 30
    assert other["document_type"] == "other" and other["items"] == []


def test_unreadable_evidence_is_kept_as_failed(monkeypatch):
    def boom(*a, **k):
        raise llm.LLMError("down")

    monkeypatch.setattr(llm, "generate_json", boom)
    status, extracted = engine.read_evidence(b"x", "image/png", "bill.png", "en")
    assert status == "failed" and extracted["items"] == []


# ---------- law matching and the citation safety net ----------
def test_analysis_for_the_mrp_scenario():
    facts, queries = engine.extract_facts(PROBLEM, "en")
    facts = engine.apply_answers(facts, {"parties.opposite_party": "Local Store", "dates.event": "10/11/2026"})
    analysis = engine.build_analysis(facts, evidence_pair(), queries, "en", index=demo_index())
    assert analysis["can_proceed"] and analysis["sections"]
    index = demo_index()
    for s in analysis["sections"]:  # every cited section really exists and its excerpt really comes from it
        real = next(x for x in index.sections if x.section_no == s["section"])
        assert s["heading"] == real.heading and s["excerpt"].strip("… ").split(" …")[0][:20] in " ".join(real.text.split())
    assert analysis["forum"]["verified"] is False and "not yet verified" in analysis["limitation_note"]
    assert [d["template_id"] for d in analysis["recommended_documents"]][-1] == "consumer_complaint"
    assert analysis["disclaimer"]


def test_made_up_sections_and_quotes_are_dropped():
    index = demo_index()
    hits = [Hit(index.sections[0], 1.0), Hit(index.sections[1], 0.9)]
    real_quote = "A seller must not charge a buyer more than the maximum retail price"
    picks = [
        PickOut(candidate=99, quote="x" * 20, why_applies="not a candidate", confidence="high"),
        PickOut(candidate=1, quote=real_quote, why_applies="good", confidence="high"),
        PickOut(candidate=1, quote=real_quote, why_applies="duplicate", confidence="high"),
        PickOut(candidate=2, quote="The seller must give every buyer a free gift", why_applies="invented quote", confidence="high"),
        PickOut(candidate=2, quote=" ".join(["word"] * 30), why_applies="too long", confidence="high"),
    ]
    kept = engine.verify_picks(picks, hits)
    assert [(k["section"], k["why_applies"]) for k in kept] == [("1", "good")]


def test_the_engine_abstains_instead_of_guessing(monkeypatch):
    facts, queries = engine.extract_facts(PROBLEM, "en")
    other = engine.build_analysis({**facts, "category": "other"}, [], queries, "en", index=demo_index())
    assert not other["can_proceed"] and other["abstained_reason"] and other["sections"] == [] and other["recommended_documents"] == []
    nothing = engine.build_analysis(facts, [], ["zebra astronomy telescope"], "en", index=demo_index())
    assert not nothing["can_proceed"]

    # the model invents a quotation: every pick is dropped, so there is nothing left to cite
    monkeypatch.setattr(fake_llm, "respond", lambda *a, **k: {"picks": [{"candidate": 1, "quote": "completely invented words here", "why_applies": "x", "confidence": "high"}]})
    llm.clear_cache()
    invented = engine.build_analysis(facts, [], queries, "en", index=demo_index())
    assert not invented["can_proceed"] and invented["sections"] == []


# ---------- drafts ----------
def test_draft_uses_verified_grounds_and_lists_what_is_missing():
    facts, queries = engine.extract_facts(PROBLEM, "en")
    facts = engine.apply_answers(facts, {"parties.opposite_party": "Local Store", "dates.event": "10/11/2026"})
    analysis = engine.build_analysis(facts, evidence_pair(), queries, "en", index=demo_index())
    built = engine.build_draft(7, facts, analysis, evidence_pair(), templates.get_template("legal_metrology_complaint"),
                               {"address": "12 MG Road"}, "en", "Asha Verma")
    text = built["content"]
    assert "Asha Verma" in text and "12 MG Road" in text and "Local Store" in text
    assert "Section 1 of the DEMO law" in text            # grounds come from the verified sections
    assert "Annexure A: Bill or receipt (bill.png)" in text and "Annexure B: Product label (label.png)" in text
    assert "₹40" in text and "₹30" in text                # price charged and MRP come from the proof
    assert "[__opposite_party_address__]" in text and built["details"]["missing"] == ["opposite_party_address"]
    assert built["details"]["case_id"] == "7" and built["details"]["template_id"] == "legal_metrology_complaint"


def test_draft_in_hindi_and_user_name_is_never_sent_to_the_model(monkeypatch):
    seen = []
    real = llm.generate_json

    def spy(system, prompt, schema, images=None):
        seen.append(prompt)
        return real(system, prompt, schema, images)

    monkeypatch.setattr(llm, "generate_json", spy)
    facts, queries = engine.extract_facts(PROBLEM, "hi")
    analysis = engine.build_analysis(facts, [], queries, "hi", index=demo_index())
    built = engine.build_draft(1, facts, analysis, [], templates.get_template("consumer_complaint"), {}, "hi", "Secret Person")
    assert "शिकायतकर्ता: Secret Person" in built["content"] and "बनाम" in built["content"]
    assert seen and not any("Secret Person" in p for p in seen)


def test_filing_guides_and_hints():
    guide = engine.filing_guide("consumer_overcharge_mrp", "en")
    assert guide["portal_url"] == "https://e-jagriti.gov.in" and guide["verified"] is False and len(guide["steps"]) >= 5
    assert engine.filing_guide("other", "en") is None
    assert engine.filing_guide("online_fraud", "hi")["helpline"]
    assert engine.evidence_hints("consumer_overcharge_mrp", "hi")


# ---------- uploads ----------
def test_image_upload_is_cleaned_and_fake_files_are_refused():
    from PIL import Image

    exif = Image.Exif()
    exif[0x010F] = "SecretCamera"
    buf = io.BytesIO()
    Image.new("RGB", (3000, 2000), "red").save(buf, "JPEG", exif=exif)
    assert b"SecretCamera" in buf.getvalue()
    stored, mime, kind, ext = uploads.prepare(buf.getvalue())
    assert (mime, kind, ext) == ("image/jpeg", "photo", "jpg") and b"SecretCamera" not in stored
    assert max(Image.open(io.BytesIO(stored)).size) <= 2000
    assert uploads.prepare(b"%PDF-1.4 x")[1:] == ("application/pdf", "pdf", "pdf")
    for bad in (b"hello world", b"\xff\xd8\xff not really an image"):
        with pytest.raises(uploads.UploadProblem):
            uploads.prepare(bad)
