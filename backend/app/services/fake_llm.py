"""The "fake" AI provider: deterministic answers with no network and no key.

It is used by the automated tests and while developing the website. It understands the prompts
that case_engine builds (see the PROMPT markers there) and answers from simple rules:
  * facts: keywords decide the category; amounts and a date are picked out of the text
  * proof: the FILE NAME decides what the "photo" shows (a name containing "label" is a product
    label with an MRP of 30; "bill", "receipt" or "invoice" is a bill with a price of 40)
  * law: picks the first candidate sections it is shown, quoting their first words
It never reads the picture itself. The real provider (gemini) does.
"""
import re

from app.services.parsing import parse_amount, parse_date
from app.services.retrieval import tokenize

CATEGORY_WORDS = [
    ("rti_no_reply", ("rti", "right to information", "pio", "सूचना का अधिकार")),
    ("online_fraud", ("fraud", "scam", "otp", "phishing", "fake link", "धोखाधड़ी", "ठगी")),
    ("consumer_overcharge_mrp", ("mrp", "maximum retail", "above the printed", "charged me more", "overcharg", "ज़्यादा वसूल", "ज्यादा वसूल")),
    ("consumer_refund_denied", ("refund", "रिफ़ंड", "रिफंड", "money back")),
    ("consumer_defective_goods_or_service", ("defective", "stopped working", "not working", "broken", "faulty", "खराब", "replace")),
]
QUERIES = {
    "consumer_overcharge_mrp": ["selling above the maximum retail price printed on the package", "unfair trade practice overcharging consumer", "packaged commodity declaration of retail price"],
    "consumer_defective_goods_or_service": ["defective goods remedy replace or refund", "deficiency in service consumer complaint", "product liability defect"],
    "consumer_refund_denied": ["refund of price paid by consumer", "unfair trade practice refusing refund", "consumer complaint refund"],
    "rti_no_reply": ["time limit to reply to a request for information", "first appeal against no decision on information request", "public information officer duty to reply"],
    "online_fraud": ["cheating by personation using a computer resource", "fraud through electronic payment", "report of online financial fraud"],
    "other": ["consumer complaint", "request for information"],
}
RELIEF = {
    "en": {
        "consumer_overcharge_mrp": ["Refund of the amount charged above the printed price", "An order to stop charging above the printed price", "Costs of this complaint"],
        "other": ["Appropriate relief as the authority finds fit", "Costs of this complaint"],
    },
    "hi": {
        "consumer_overcharge_mrp": ["छपी कीमत से अधिक वसूली गई राशि की वापसी", "छपी कीमत से अधिक वसूली रोकने का आदेश", "इस शिकायत का खर्च"],
        "other": ["प्राधिकरण जो उचित समझे वह समाधान", "इस शिकायत का खर्च"],
    },
}


def _between(prompt: str, start: str, end: str) -> str:
    match = re.search(re.escape(start) + r"\n(.*?)\n" + re.escape(end), prompt, re.S)
    return match.group(1) if match else ""


def _has(low: str, words) -> bool:
    """Short ASCII keywords such as 'rti' must be whole words ("party" is not RTI)."""
    for w in words:
        if w.isascii() and w.replace(" ", "").isalnum() and len(w) <= 4:
            if re.search(r"\b" + re.escape(w) + r"\b", low):
                return True
        elif w in low:
            return True
    return False


def _facts(prompt: str) -> dict:
    problem = _between(prompt, "PROBLEM (data):\n<<<", ">>>") or _between(prompt, "PROBLEM (data):", ">>>")
    problem = problem.replace("<<<", "").strip()
    low = problem.lower()
    category = "other"
    for name, words in CATEGORY_WORDS:
        if _has(low, words):
            category = name
            break
    amounts = [a for a in (parse_amount(m) for m in re.findall(r"(?:₹|rs\.?|inr)\s*([\d,]+(?:\.\d+)?)", low)) if a is not None]
    paid = (max(amounts) if category == "consumer_overcharge_mrp" else amounts[0]) if amounts else None
    event = None
    for m in re.findall(r"\b\d{1,2}[/\-.]\d{1,2}[/\-.]\d{2,4}\b|\b\d{4}-\d{2}-\d{2}\b", problem):
        event = parse_date(m)
        if event:
            break
    extra = {}
    product = re.search(r"(?:packet|pack|bottle|box|tin|jar) of ([a-zA-Z ]{3,30}?)(?: from| for|\.|,| at|$)", problem)
    if product:
        extra["product_name"] = product.group(1).strip()
    return {
        "category": category, "summary": " ".join(problem.split())[:300], "user_name": None, "opposite_party": None,
        "event_date": event, "amount_paid": paid, "amount_claimed": None, "extra": extra,
        "search_queries": QUERIES.get(category, QUERIES["other"]),
    }


def _evidence(prompt: str) -> dict:
    name = (re.search(r"FILE NAME \(data\): (.*)", prompt) or [None, ""])[1].lower()
    if "label" in name or "packet" in name or "pack" in name:
        return {"document_type": "product_label", "fields": {"product": "Biscuits 200 g"},
                "items": [{"name": "Biscuits 200 g", "quantity": None, "price_charged": None, "mrp_printed": 30}], "notes": "Demo reading (fake provider)."}
    if any(w in name for w in ("bill", "receipt", "invoice")):
        return {"document_type": "bill", "fields": {"shop_name": "Local General Store", "total": "40"},
                "items": [{"name": "Biscuits", "quantity": 1, "price_charged": 40, "mrp_printed": None}],
                "notes": "Demo reading (fake provider). The date could not be read."}
    return {"document_type": "other", "fields": {}, "items": [], "notes": "Demo reading (fake provider): nothing could be read from this file."}


def _candidates(prompt: str) -> list:
    found = []
    for m in re.finditer(r"^\[(\d+)\] (.*)\nTEXT: (.*)$", prompt, re.M):
        found.append((int(m.group(1)), m.group(2), m.group(3)))
    return found


def _quote(text: str, words: int = 12) -> str:
    return " ".join(text.split()[:words])


def _match(prompt: str) -> dict:
    picks = []
    for rank, (number, label, text) in enumerate(_candidates(prompt)[:3]):
        quote = _quote(text)
        picks.append({"candidate": number, "quote": quote, "confidence": ["high", "medium", "low"][rank],
                      "why_applies": f"This provision deals with: {label.split(' | ')[-1]}. It says: \"{quote}\""})
    return {"picks": picks}


def _answer(prompt: str) -> dict:
    cands = _candidates(prompt)
    if not cands:
        return {"answer": "I could not find a provision that answers this.", "picks": []}
    number, label, text = cands[0]
    quote = _quote(text)
    return {"answer": f"{label}: {_quote(text, 40)} (Demo answer from the fake AI provider.)",
            "picks": [{"candidate": number, "quote": quote, "confidence": "medium", "why_applies": ""}]}


def _narrative(prompt: str) -> dict:
    language = (re.search(r"LANGUAGE: (\w+)", prompt) or [None, "en"])[1]
    category = (re.search(r"CATEGORY: (\w+)", prompt) or [None, "other"])[1]
    summary = (_between(prompt, "SUMMARY (data):", "END SUMMARY") or "").strip()
    relief = RELIEF.get(language, RELIEF["en"]).get(category) or RELIEF.get(language, RELIEF["en"])["other"]
    return {"facts_narrative": summary or ("मामले के तथ्य ऊपर बताए अनुसार हैं।" if language == "hi" else "The facts are as set out by the complainant."),
            "suggested_relief": relief}


def _document(prompt: str) -> dict:
    name = (re.search(r"FILE NAME \(data\): (.*)", prompt) or [None, "document"])[1]
    return {"summary": f"Demo summary of '{name}' from the fake AI provider. A real summary appears when LLM_PROVIDER is set to a real model.",
            "flagged_clauses": [{"clause": "Sample clause (demo)", "risk_level": "low", "reason": "The fake provider does not read real documents."}],
            "next_steps": ["Read the document fully before you sign.", "Ask a lawyer about anything you do not understand."]}


HANDLERS = {"FactsOut": _facts, "EvidenceOut": _evidence, "MatchOut": _match, "AnswerOut": _answer,
            "NarrativeOut": _narrative, "DocSummaryOut": _document}


def respond(schema_name: str, system: str, prompt: str, images=None) -> dict:
    return HANDLERS[schema_name](prompt)


def embed(text: str) -> list:
    """The same offline stand-in for an embedding that the law loader uses (ingest/embeddings.py),
    so questions and stored sections can be compared."""
    from ingest.embeddings import FakeEmbedder

    return FakeEmbedder().embed([text])[0]
