"""Checks the user's claim against their proof. Plain Python, no AI: a number on a bill is either
bigger than the number on the label or it is not.

Each check is {id, label, status, detail, evidence_id} with status
  supported     the proof backs up what the user says
  contradicted  the proof says something different
  unverified    we could not tell (missing or unreadable proof)
"""
import re
from typing import Optional

from app.services.catalog import get_category
from app.services.parsing import format_money, parse_amount, parse_date

MSG = {
    "en": {
        "label_price": "Price charged against the MRP printed",
        "label_amount": "Amount you paid against the bill",
        "label_date": "Date of the event against the bill",
        "label_evidence": "Proof that would normally be needed",
        "price_over": "{item}: charged {charged}; the MRP printed is {mrp}. That is {diff} above the MRP.",
        "price_ok": "{item}: charged {charged}; the MRP printed is {mrp}. The price is not above the MRP.",
        "price_missing": "We could not find both a price charged and a printed MRP in your proof. Add a photo of the bill and of the product label.",
        "amount_same": "You say you paid {paid}; the bill total is {total}. They match.",
        "amount_diff": "You say you paid {paid}, but the bill total is {total}.",
        "amount_no_bill": "There is no readable bill total to compare with the {paid} you paid.",
        "amount_no_claim": "A bill total of {total} was found, but you have not told us how much you paid.",
        "date_same": "You say it happened on {event}; the bill is dated {bill}. They match.",
        "date_diff": "You say it happened on {event}, but the bill is dated {bill}.",
        "date_no_bill": "There is no readable bill date to compare with {event}.",
        "date_no_claim": "The bill is dated {bill}, but you have not told us the date of the event.",
        "evidence_have": "{kind}: found in your proof.",
        "evidence_lack": "{kind}: not found. It would strengthen your case.",
        "kinds": {"bill": "Bill or receipt", "product_label": "Product label", "shop_board": "Shop board", "notice": "Notice or application", "other": "Other proof"},
        "item_default": "The item",
    },
    "hi": {
        "label_price": "वसूली गई कीमत और छपे MRP की तुलना",
        "label_amount": "आपके चुकाए पैसे और बिल की तुलना",
        "label_date": "घटना की तारीख और बिल की तुलना",
        "label_evidence": "आम तौर पर ज़रूरी सबूत",
        "price_over": "{item}: {charged} वसूले गए; छपा MRP {mrp} है। यह MRP से {diff} ज़्यादा है।",
        "price_ok": "{item}: {charged} वसूले गए; छपा MRP {mrp} है। कीमत MRP से ज़्यादा नहीं है।",
        "price_missing": "आपके सबूत में वसूली गई कीमत और छपा MRP, दोनों नहीं मिले। बिल और उत्पाद के लेबल की फ़ोटो जोड़ें।",
        "amount_same": "आप कहते हैं कि आपने {paid} चुकाए; बिल का कुल {total} है। दोनों मेल खाते हैं।",
        "amount_diff": "आप कहते हैं कि आपने {paid} चुकाए, पर बिल का कुल {total} है।",
        "amount_no_bill": "आपके चुकाए {paid} से तुलना के लिए बिल का पढ़ने लायक कुल नहीं मिला।",
        "amount_no_claim": "बिल का कुल {total} मिला, पर आपने नहीं बताया कि कितने चुकाए।",
        "date_same": "आप कहते हैं कि यह {event} को हुआ; बिल पर {bill} की तारीख है। दोनों मेल खाते हैं।",
        "date_diff": "आप कहते हैं कि यह {event} को हुआ, पर बिल पर {bill} की तारीख है।",
        "date_no_bill": "{event} से तुलना के लिए बिल की पढ़ने लायक तारीख नहीं मिली।",
        "date_no_claim": "बिल पर {bill} की तारीख है, पर आपने घटना की तारीख नहीं बताई।",
        "evidence_have": "{kind}: आपके सबूत में मिला।",
        "evidence_lack": "{kind}: नहीं मिला। इससे आपका मामला मज़बूत होगा।",
        "kinds": {"bill": "बिल या रसीद", "product_label": "उत्पाद का लेबल", "shop_board": "दुकान का बोर्ड", "notice": "नोटिस या आवेदन", "other": "अन्य सबूत"},
        "item_default": "सामान",
    },
}

BILL_TOTAL_KEYS = ("total", "grand_total", "total_amount", "net_amount", "bill_total", "amount")
BILL_DATE_KEYS = ("date", "bill_date", "invoice_date", "purchase_date")


def _tokens(text: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9\u0900-\u097f]+", (text or "").lower()) if len(t) > 2}


def _usable(evidence: list[dict]) -> list[dict]:
    return [e for e in evidence if e.get("status") != "failed" and e.get("extracted")]


def _first_field(extracted: dict, keys: tuple[str, ...]) -> Optional[str]:
    fields = {str(k).lower(): v for k, v in (extracted.get("fields") or {}).items()}
    for key in keys:
        if fields.get(key):
            return fields[key]
    return None


def _bill_total(extracted: dict) -> Optional[float]:
    value = parse_amount(_first_field(extracted, BILL_TOTAL_KEYS))
    if value is not None:
        return value
    items = extracted.get("items") or []
    prices = []
    for item in items:
        price = parse_amount(item.get("price_charged"))
        if price is None:
            return None
        quantity = parse_amount(item.get("quantity"))
        prices.append(price * (quantity if quantity else 1))
    return sum(prices) if prices else None


def _price_checks(evidence: list[dict], m: dict) -> list[dict]:
    charged_only, mrp_only, both = [], [], []
    for ev in evidence:
        for item in (ev["extracted"].get("items") or []):
            charged, mrp = parse_amount(item.get("price_charged")), parse_amount(item.get("mrp_printed"))
            entry = (ev, item, charged, mrp)
            if charged is not None and mrp is not None:
                both.append(entry)
            elif charged is not None:
                charged_only.append(entry)
            elif mrp is not None:
                mrp_only.append(entry)

    pairs = [(ev, item, charged, mrp) for ev, item, charged, mrp in both]
    used = set()
    for ev, item, charged, _ in charged_only:
        best, best_score = None, 0
        for index, (ev2, item2, _, mrp2) in enumerate(mrp_only):
            if index in used:
                continue
            score = len(_tokens(item.get("name", "")) & _tokens(item2.get("name", "")))
            if score > best_score:
                best, best_score = index, score
        if best is None and len(charged_only) == 1 and len(mrp_only) == 1:
            best = 0  # one price and one MRP: they can only belong together
        if best is not None:
            used.add(best)
            pairs.append((ev, item, charged, mrp_only[best][3]))

    checks = []
    for number, (ev, item, charged, mrp) in enumerate(pairs, start=1):
        name = (item.get("name") or "").strip() or m["item_default"]
        over = charged - mrp
        ok = over > 0.005
        text = m["price_over" if ok else "price_ok"].format(
            item=name, charged=format_money(charged), mrp=format_money(mrp), diff=format_money(round(over, 2)))
        checks.append({
            "id": "price_vs_mrp" if len(pairs) == 1 else f"price_vs_mrp_{number}",
            "label": m["label_price"], "status": "supported" if ok else "contradicted",
            "detail": text, "evidence_id": ev["id"],
        })
    if not checks:
        checks.append({"id": "price_vs_mrp", "label": m["label_price"], "status": "unverified",
                       "detail": m["price_missing"], "evidence_id": None})
    return checks


def verify_claim(facts: dict, evidence: list[dict], language: str = "en") -> list[dict]:
    """facts and evidence are the plain dicts stored on the case (see the API contract)."""
    m = MSG.get(language, MSG["en"])
    category = facts.get("category")
    usable = _usable(evidence)
    bills = [e for e in usable if e["extracted"].get("document_type") == "bill"]
    checks: list[dict] = []

    if category == "consumer_overcharge_mrp":
        checks.extend(_price_checks(usable, m))

    paid = parse_amount((facts.get("amounts") or {}).get("paid"))
    total, total_ev = None, None
    for ev in bills:
        total = _bill_total(ev["extracted"])
        if total is not None:
            total_ev = ev
            break
    if paid is not None or total is not None:
        if paid is not None and total is not None:
            same = abs(paid - total) < 0.5
            checks.append({"id": "amount_vs_bill", "label": m["label_amount"], "status": "supported" if same else "contradicted",
                           "detail": m["amount_same" if same else "amount_diff"].format(paid=format_money(paid), total=format_money(total)),
                           "evidence_id": total_ev["id"]})
        elif paid is not None:
            checks.append({"id": "amount_vs_bill", "label": m["label_amount"], "status": "unverified",
                           "detail": m["amount_no_bill"].format(paid=format_money(paid)), "evidence_id": None})
        else:
            checks.append({"id": "amount_vs_bill", "label": m["label_amount"], "status": "unverified",
                           "detail": m["amount_no_claim"].format(total=format_money(total)), "evidence_id": total_ev["id"]})

    event = parse_date((facts.get("dates") or {}).get("event"))
    bill_date, date_ev = None, None
    for ev in bills:
        bill_date = parse_date(_first_field(ev["extracted"], BILL_DATE_KEYS))
        if bill_date:
            date_ev = ev
            break
    if event or bill_date:
        if event and bill_date:
            same = event == bill_date
            checks.append({"id": "date_vs_bill", "label": m["label_date"], "status": "supported" if same else "contradicted",
                           "detail": m["date_same" if same else "date_diff"].format(event=event, bill=bill_date), "evidence_id": date_ev["id"]})
        elif event:
            checks.append({"id": "date_vs_bill", "label": m["label_date"], "status": "unverified",
                           "detail": m["date_no_bill"].format(event=event), "evidence_id": None})
        else:
            checks.append({"id": "date_vs_bill", "label": m["label_date"], "status": "unverified",
                           "detail": m["date_no_claim"].format(bill=bill_date), "evidence_id": date_ev["id"]})

    present = {e["extracted"].get("document_type") for e in usable}
    for kind in get_category(category).get("expected_evidence", []):
        have = kind in present
        first = next((e for e in usable if e["extracted"].get("document_type") == kind), None)
        checks.append({"id": f"evidence_{kind}", "label": m["label_evidence"], "status": "supported" if have else "unverified",
                       "detail": m["evidence_have" if have else "evidence_lack"].format(kind=m["kinds"].get(kind, kind)),
                       "evidence_id": first["id"] if first else None})
    return checks


def derived_values(evidence: list[dict]) -> dict:
    """The price charged and the MRP printed, for filling a document (first matching pair)."""
    for check_ev in _usable(evidence):
        for item in check_ev["extracted"].get("items") or []:
            charged, mrp = parse_amount(item.get("price_charged")), parse_amount(item.get("mrp_printed"))
            if charged is not None and mrp is not None:
                return {"price_charged": charged, "mrp_printed": mrp}
    charged = next((parse_amount(i.get("price_charged")) for e in _usable(evidence) for i in e["extracted"].get("items") or [] if parse_amount(i.get("price_charged")) is not None), None)
    mrp = next((parse_amount(i.get("mrp_printed")) for e in _usable(evidence) for i in e["extracted"].get("items") or [] if parse_amount(i.get("mrp_printed")) is not None), None)
    return {k: v for k, v in (("price_charged", charged), ("mrp_printed", mrp)) if v is not None}
