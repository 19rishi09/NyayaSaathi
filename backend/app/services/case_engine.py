"""The case engine: turns "what happened" plus proof into law, checks, a forum and a draft.

Every stage is its own function so that it can be tested alone:

  extract_facts      problem text            -> facts (AI), cleaned by code
  missing_questions  facts                   -> the questions still worth asking (code, from categories.yaml)
  apply_answers      facts + user's answers  -> updated facts (code)
  read_evidence      a photo or PDF          -> what is on it (AI), cleaned by code
  match_law          facts                   -> sections that apply (search + AI), then CHECKED by code
  build_analysis     all of the above        -> the Analysis of the API contract
  build_draft        a template + the case   -> a document (AI writes only the facts story and the relief)
  filing_guide       the category            -> steps for the right portal (from filing_guides.yaml)

What the AI may and may not do:
  * It never decides money limits, deadlines, forums or fees: those come from the YAML files.
  * Every law section it picks is checked: it must be one of the sections we showed it, and the
    quotation it gives must really appear in that section's text. Anything else is dropped.
  * If nothing survives, the analysis abstains (can_proceed = False) and no draft is offered.
"""
import json
import re
from copy import deepcopy
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from typing import Optional

from app.services import catalog, llm, retrieval, templates, verification
from app.services.case_schemas import EvidenceOut, FactsOut, MatchOut, NarrativeOut
from app.services.parsing import clean_text, format_money, parse_amount, parse_date

DOC_TYPES = ("bill", "product_label", "shop_board", "notice", "other")
CONFIDENCE = ("high", "medium", "low")
MAX_PICKS = 5
QUOTE_MAX_WORDS = 25

DISCLAIMER = {
    "en": "This is legal information to help you understand your options. It is not legal advice and does not replace a lawyer.",
    "hi": "यह आपके विकल्प समझने में मदद के लिए कानूनी जानकारी है। यह कानूनी सलाह नहीं है और वकील का विकल्प नहीं है।",
}
NOT_VERIFIED = {"en": "not yet verified", "hi": "अभी सत्यापित नहीं"}
ABSTAIN = {
    "other": {
        "en": "This does not look like a consumer complaint, an RTI matter or an online fraud, which are the matters this service supports.",
        "hi": "यह उपभोक्ता शिकायत, RTI या ऑनलाइन धोखाधड़ी जैसा नहीं लगता, जबकि यही मामले इस सेवा में समर्थित हैं।",
    },
    "no_law": {
        "en": "We could not find a provision in our loaded laws that clearly fits your situation, so we will not guess.",
        "hi": "हमारे उपलब्ध कानूनों में हमें ऐसा प्रावधान नहीं मिला जो आपकी स्थिति पर साफ़ बैठता हो, इसलिए हम अनुमान नहीं लगाएँगे।",
    },
}


class AnswerError(ValueError):
    """The user's answer to a question cannot be used (shown to them as a 422)."""


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------
def empty_facts() -> dict:
    return {
        "category": None, "summary": "",
        "parties": {"user": None, "opposite_party": None},
        "dates": {"event": None},
        "amounts": {"paid": None, "claimed": None},
        "extra": {},
    }


def get_path(data: dict, path: str):
    node = data
    for part in path.split("."):
        if not isinstance(node, dict):
            return None
        node = node.get(part)
    return node


def _set_path(data: dict, path: str, value) -> None:
    parts = path.split(".")
    node = data
    for part in parts[:-1]:
        node = node.setdefault(part, {})
    node[parts[-1]] = value


def _safe(text: str) -> str:
    """User text goes between <<< >>> markers in prompts, so it must not contain them."""
    return (text or "").replace("<<<", "< < <").replace(">>>", "> > >")


def _key(raw: str) -> str:
    return re.sub(r"[^a-z0-9_]+", "_", str(raw).strip().lower()).strip("_")[:40]


def _not_in_future(iso: Optional[str]) -> Optional[str]:
    if not iso:
        return None
    return iso if date.fromisoformat(iso) <= date.today() + timedelta(days=1) else None


# ---------------------------------------------------------------------------
# 1. facts
# ---------------------------------------------------------------------------
FACTS_SYSTEM = (
    "You read a person's description of a problem in India and pull out the facts. The matters this "
    "service supports are consumer complaints, RTI (Right to Information) and online fraud. "
    "Choose exactly one category from CATEGORIES (use 'other' if none fits). "
    "Write `summary` in the person's language (LANGUAGE), one to three plain sentences, using only what they said. "
    "Fill a fact only if the person stated it; otherwise leave it null. Amounts are rupees as numbers. "
    "Give a date only if a full date is stated, as YYYY-MM-DD. "
    "`extra` may hold other useful facts such as product_name (short strings). "
    "`search_queries` are three short ENGLISH phrases describing the legal issue, for searching Indian statutes; "
    "they must not contain personal details."
)


def normalize_facts(raw: FactsOut, problem: str) -> dict:
    facts = empty_facts()
    category = (raw.category or "").strip()
    facts["category"] = category if category in catalog.category_keys() else "other"
    facts["summary"] = clean_text(raw.summary, 600) or clean_text(problem, 300)
    facts["parties"]["user"] = clean_text(raw.user_name, 120) or None
    facts["parties"]["opposite_party"] = clean_text(raw.opposite_party, 120) or None
    facts["dates"]["event"] = _not_in_future(parse_date(raw.event_date))
    facts["amounts"]["paid"] = parse_amount(raw.amount_paid)
    facts["amounts"]["claimed"] = parse_amount(raw.amount_claimed)
    for key, value in list((raw.extra or {}).items())[:10]:
        k, v = _key(key), clean_text(value, 200)
        if k and v:
            facts["extra"][k] = v
    return facts


def clean_queries(queries: list, facts: dict) -> list:
    out = [clean_text(q, 120) for q in (queries or []) if clean_text(q, 120)][:3]
    return out or [facts.get("summary") or ""]


def extract_facts(problem: str, language: str) -> tuple[dict, list]:
    prompt = (
        f"TASK: facts\nLANGUAGE: {language}\nCATEGORIES: {', '.join(catalog.category_keys())}\n"
        f"PROBLEM (data):\n<<<\n{_safe(problem)}\n>>>"
    )
    raw = llm.generate_json(FACTS_SYSTEM, prompt, FactsOut)
    facts = normalize_facts(raw, problem)
    return facts, clean_queries(raw.search_queries, facts)


def make_title(facts: dict, problem: str, language: str) -> str:
    label = catalog.pick(catalog.get_category(facts.get("category"))["label"], language)
    other = facts.get("parties", {}).get("opposite_party")
    if facts.get("category") and facts["category"] != "other":
        return f"{label}: {other}"[:200] if other else label[:200]
    return (clean_text(problem, 60) or label)[:200]


# ---------------------------------------------------------------------------
# 2. questions and answers (code only: no AI, so no AI quota is used)
# ---------------------------------------------------------------------------
def missing_questions(facts: dict, language: str) -> list:
    out = []
    for path in catalog.get_category(facts.get("category")).get("required_facts", []):
        if get_path(facts, path) in (None, ""):
            out.append({"id": path, "field": path, "text": catalog.fact_question_text(path, language)})
    return out[:3]


def apply_answers(facts: dict, answers: dict) -> dict:
    allowed = set((catalog._load("categories.yaml").get("fact_questions") or {}).keys())
    updated = deepcopy(facts)
    for qid, raw in (answers or {}).items():
        if qid not in allowed:
            raise AnswerError(f"Unknown question: {qid}")
        text = clean_text(raw, 500)
        if not text:
            continue
        if qid.startswith("amounts."):
            number = parse_amount(text)
            if number is None:
                raise AnswerError("Please enter the amount as a number, for example 450.")
            _set_path(updated, qid, number)
        elif qid.startswith("dates."):
            iso = parse_date(text)
            if iso is None:
                raise AnswerError("Please enter the date as day/month/year, for example 12/11/2026.")
            if _not_in_future(iso) is None:
                raise AnswerError("The date cannot be in the future.")
            _set_path(updated, qid, iso)
        else:
            _set_path(updated, qid, text[:120])
    return updated


# ---------------------------------------------------------------------------
# 3. evidence
# ---------------------------------------------------------------------------
EVIDENCE_SYSTEM = (
    "You read one photo or PDF that a person uploaded as proof for a consumer or RTI matter in India: a bill, "
    "a product label, a shop board, a notice or something else. Report only what you can actually read. "
    "document_type is one of: bill, product_label, shop_board, notice, other. "
    "`fields` holds readable facts as short key/value strings (for a bill: shop_name, date, total; for a label: "
    "product, mrp). `items` holds line items with name, quantity, price_charged (what the bill charged) and "
    "mrp_printed (the maximum retail price printed on the pack). NEVER guess an unreadable value: leave it out "
    "or use null, and say so in `notes`."
)


def normalize_extracted(raw: dict) -> dict:
    doc_type = raw.get("document_type")
    fields = {}
    for key, value in list((raw.get("fields") or {}).items())[:30]:
        k, v = _key(key), clean_text(value, 300)
        if k and v:
            fields[k] = v
    items = []
    for item in (raw.get("items") or [])[:30]:
        item = item if isinstance(item, dict) else item.model_dump()
        items.append({
            "name": clean_text(item.get("name"), 120),
            "quantity": parse_amount(item.get("quantity")),
            "price_charged": parse_amount(item.get("price_charged")),
            "mrp_printed": parse_amount(item.get("mrp_printed")),
        })
    return {"document_type": doc_type if doc_type in DOC_TYPES else "other", "fields": fields,
            "items": items, "notes": clean_text(raw.get("notes"), 500)}


def read_evidence(data: bytes, mime: str, filename: str, language: str) -> tuple[str, dict]:
    """Returns ("processed" | "failed", extracted). A failure to read is not an error for the
    user: the file is kept so they can see it and remove it."""
    prompt = f"TASK: evidence\nLANGUAGE: {language}\nFILE NAME (data): {_safe(clean_text(filename, 120))}"
    try:
        raw = llm.generate_json(EVIDENCE_SYSTEM, prompt, EvidenceOut, images=[(mime, data)])
    except llm.LLMError:
        note = "हम इस फ़ाइल को पढ़ नहीं सके।" if language == "hi" else "We could not read this file."
        return "failed", {"document_type": "other", "fields": {}, "items": [], "notes": note}
    return "processed", normalize_extracted(raw.model_dump())


# ---------------------------------------------------------------------------
# 4. law matching, with every pick checked by code
# ---------------------------------------------------------------------------
MATCH_SYSTEM = (
    "You decide which of the numbered CANDIDATE sections of Indian law apply to the facts. Choose ONLY from the "
    "candidates, by their number. For each choice give: candidate (the number); why_applies (one or two plain "
    "sentences in LANGUAGE); quote (an exact quotation of at most 25 words copied word for word from that "
    "candidate's TEXT, showing why it is relevant); confidence (high, medium or low). If no candidate clearly "
    "applies, return an empty list. Do not cite anything that is not a candidate."
)


def _norm(text: str) -> str:
    text = (text or "").replace("“", '"').replace("”", '"').replace("‘", "'").replace("’", "'")
    text = text.replace("—", "-").replace("–", "-")
    return re.sub(r"\s+", " ", text).strip().strip("\"'.,;: ").lower()


def candidates_block(hits: list) -> str:
    lines = []
    for number, hit in enumerate(hits, start=1):
        s = hit.section
        lines.append(f"[{number}] {s.act_name} | Section {s.section_no} | {s.heading}\nTEXT: {' '.join(s.text.split())[:1800]}")
    return "\n".join(lines)


def _excerpt(text: str, quote: str) -> str:
    flat = " ".join(text.split())
    at = flat.lower().find(_norm(quote)) if _norm(quote) else -1
    if at < 0:
        return flat[:400]
    start = max(0, at - 120)
    end = min(len(flat), at + len(quote) + 280)
    return ("… " if start else "") + flat[start:end] + (" …" if end < len(flat) else "")


def verify_picks(picks: list, hits: list) -> list:
    """The safety net. A pick survives only if (1) it points at one of the sections we showed the
    model and (2) its quotation really appears in that section's text. Returns the contract's sections."""
    kept, seen = [], set()
    for pick in picks:
        if not 1 <= pick.candidate <= len(hits):
            continue
        section = hits[pick.candidate - 1].section
        quote = _norm(pick.quote)
        words = len(quote.split())
        if len(quote) < 8 or words > QUOTE_MAX_WORDS or quote not in _norm(section.text):
            continue
        ident = (section.act_id, section.section_no)
        if ident in seen:
            continue
        seen.add(ident)
        kept.append({
            "act": section.act_name, "act_id": section.act_id, "section": section.section_no,
            "heading": section.heading, "excerpt": _excerpt(section.text, pick.quote),
            "why_applies": clean_text(pick.why_applies, 500),
            "confidence": pick.confidence if pick.confidence in CONFIDENCE else "low",
        })
        if len(kept) == MAX_PICKS:
            break
    return kept


def match_law(facts: dict, queries: list, language: str, index: Optional[retrieval.Index] = None) -> list:
    """Returns verified sections (possibly empty). An empty list means: do not guess."""
    found = retrieval.search(queries, k=20, index=index)
    if found.no_good_match or not found.hits:
        return []
    shown = {k: facts.get(k) for k in ("category", "summary", "dates", "amounts", "extra")}
    shown["opposite_party_named"] = bool(facts.get("parties", {}).get("opposite_party"))  # never the user's name
    prompt = (
        f"TASK: match\nLANGUAGE: {language}\nFACTS (data): {json.dumps(shown, ensure_ascii=False)}\n"
        f"CANDIDATES:\n{candidates_block(found.hits)}"
    )
    raw = llm.generate_json(MATCH_SYSTEM.replace("LANGUAGE", f"LANGUAGE ({language})"), prompt, MatchOut)
    return verify_picks(raw.picks, found.hits)


# ---------------------------------------------------------------------------
# 5. the analysis
# ---------------------------------------------------------------------------
def forum_and_limitation(category: str, language: str) -> tuple[Optional[dict], Optional[str]]:
    rule = catalog.get_forum(catalog.get_category(category).get("forum"))
    if not rule:
        return None, None
    forum = {
        "name": catalog.pick(rule["name"], language), "portal_name": rule.get("portal_name") or "",
        "portal_url": rule.get("portal_url") or "", "notes": catalog.pick(rule.get("notes"), language) or "",
        "verified": bool(rule.get("verified")),
    }
    limit = rule.get("limitation")
    note = None
    if limit:
        note = catalog.pick(limit, language)
        if not limit.get("verified"):
            note = f"{note} ({NOT_VERIFIED.get(language, NOT_VERIFIED['en'])})"
    return forum, note


def recommended_documents(category: str, language: str) -> list:
    out = []
    for entry in catalog.get_category(category).get("templates", []):
        tpl = templates.get_template(entry["id"])
        if tpl:
            out.append({"template_id": tpl["id"], "title": catalog.pick(tpl["title"], language),
                        "reason": catalog.pick(entry.get("reason"), language) or ""})
    return out


def build_analysis(facts: dict, evidence: list, queries: list, language: str,
                   index: Optional[retrieval.Index] = None) -> dict:
    category = facts.get("category") or "other"
    sections, reason = [], None
    if category == "other":
        reason = ABSTAIN["other"][language if language in ("en", "hi") else "en"]
    else:
        sections = match_law(facts, queries, language, index)
        if not sections:
            reason = ABSTAIN["no_law"][language if language in ("en", "hi") else "en"]
    can_proceed = reason is None
    forum, limitation = forum_and_limitation(category, language) if can_proceed else (None, None)
    return {
        "can_proceed": can_proceed, "abstained_reason": reason, "sections": sections,
        "verification": verification.verify_claim(facts, evidence, language) if can_proceed else [],
        "forum": forum, "limitation_note": limitation,
        "recommended_documents": recommended_documents(category, language) if can_proceed else [],
        "disclaimer": DISCLAIMER.get(language, DISCLAIMER["en"]),
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }


# ---------------------------------------------------------------------------
# 6. drafts
# ---------------------------------------------------------------------------
NARRATIVE_SYSTEM = (
    "You write two parts of a formal complaint or letter for a person in India, in LANGUAGE, in the first person, "
    "in plain respectful words. `facts_narrative`: a short factual account (3 to 8 sentences) using ONLY the given "
    "facts and checks; do not invent names, dates, amounts or events, and do not mention law or section numbers. "
    "`suggested_relief`: one to four short items that a person in this situation could reasonably ask for. "
    "Never include the person's name or contact details."
)


def annexure_lines(evidence: list, language: str) -> list:
    kinds = verification.MSG.get(language, verification.MSG["en"])["kinds"]
    usable = [e for e in evidence if e.get("status") != "failed"]
    lines = []
    for number, ev in enumerate(usable):
        letter, n = "", number
        while True:
            letter = chr(65 + n % 26) + letter
            n = n // 26 - 1
            if n < 0:
                break
        label = "संलग्नक" if language == "hi" else "Annexure"
        lines.append(f"{label} {letter}: {kinds.get(ev['extracted'].get('document_type'), kinds['other'])} ({ev['filename']})")
    return lines


def build_grounds(sections: list, language: str) -> str:
    lines = []
    for number, s in enumerate(sections, start=1):
        if language == "hi":
            lines.append(f"{number}. {s['act']} की धारा {s['section']} ({s['heading']})")
        else:
            lines.append(f"{number}. Section {s['section']} of the {s['act']} ({s['heading']})")
    return "\n".join(lines)


def write_narrative(facts: dict, checks: list, language: str) -> NarrativeOut:
    shown = {"category": facts.get("category"), "opposite_party": facts.get("parties", {}).get("opposite_party"),
             "dates": facts.get("dates"), "amounts": facts.get("amounts"), "extra": facts.get("extra")}
    brief = [{"label": c["label"], "status": c["status"], "detail": c["detail"]} for c in checks]
    prompt = (
        f"TASK: narrative\nLANGUAGE: {language}\nCATEGORY: {facts.get('category') or 'other'}\n"
        f"SUMMARY (data):\n{_safe(facts.get('summary') or '')}\nEND SUMMARY\n"
        f"FACTS (data): {json.dumps(shown, ensure_ascii=False)}\nCHECKS (data): {json.dumps(brief, ensure_ascii=False)}"
    )
    return llm.generate_json(NARRATIVE_SYSTEM.replace("LANGUAGE", f"LANGUAGE ({language})"), prompt, NarrativeOut)


def build_draft(case_id: int, facts: dict, analysis: dict, evidence: list, template: dict,
                overrides: dict, language: str, account_name: str) -> dict:
    """Returns {"title", "content", "details"} ready to be saved as a Draft."""
    context = {
        "parties": facts.get("parties") or {}, "dates": facts.get("dates") or {}, "amounts": facts.get("amounts") or {},
        "extra": facts.get("extra") or {}, "summary": facts.get("summary") or "",
        "user": {"name": account_name}, "derived": verification.derived_values(evidence),
    }
    overrides = {k: v for k, v in (overrides or {}).items() if isinstance(v, str)}
    values, _ = templates.resolve_values(template, context, overrides)
    narrative = write_narrative(facts, analysis.get("verification") or [], language)
    relief = overrides.get("relief", "").strip() or "\n".join(
        f"{n}. {clean_text(r, 300)}" for n, r in enumerate(narrative.suggested_relief[:4], start=1))
    annex = "\n".join(annexure_lines(evidence, language)) or ("कोई नहीं" if language == "hi" else "None")
    extras = {
        "facts_narrative": clean_text(narrative.facts_narrative, 3000) or (facts.get("summary") or ""),
        "grounds": build_grounds(analysis.get("sections") or [], language),
        "annexure_list": annex, "relief": relief,
    }
    content, left = templates.render(template, language, values, extras)
    who = values.get("opposite_party") or values.get("department") or ""
    title = catalog.pick(template["title"], language) + (f": {who}" if who else "")
    return {
        "title": title[:200], "content": content,
        "details": {"case_id": str(case_id), "template_id": template["id"], "language": language, "missing": left},
    }


# ---------------------------------------------------------------------------
# 7. filing guide
# ---------------------------------------------------------------------------
def filing_guide(category: str, language: str) -> Optional[dict]:
    guide = catalog.get_guide(catalog.get_category(category).get("filing_guide"))
    if not guide:
        return None
    return {
        "portal_name": guide["portal_name"], "portal_url": guide["portal_url"], "verified": bool(guide.get("verified")),
        "steps": list(catalog.pick(guide["steps"], language) or []),
        "documents_to_upload": list(catalog.pick(guide.get("documents_to_upload"), language) or []),
        "fee_note": catalog.pick(guide.get("fee_note"), language), "helpline": guide.get("helpline"),
    }


def evidence_hints(category: str, language: str) -> list:
    return list(catalog.pick(catalog.get_category(category).get("evidence_hints"), language) or [])
