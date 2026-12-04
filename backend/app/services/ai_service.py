"""
==========================================================================
 THE AI HOOKS used by chat, document upload and the draft wizard.
 The three public functions (answer_question, analyze_document, generate_draft)
 keep their original signatures and return shapes. Each now:
   * uses the real engine (search of the loaded laws + the AI model) when the AI is
     configured (LLM_PROVIDER in .env) and law sections are loaded, and
   * otherwise returns the old demo/placeholder data, so the app keeps working before
     the AI and the law data are set up.
 The case engine (Cases screens) lives in case_engine.py.
==========================================================================
"""
import json
import re

from app.services import llm, retrieval, templates
from app.services.case_engine import candidates_block, verify_picks
from app.services.case_schemas import AnswerOut, DocSummaryOut
from app.services.parsing import clean_text



def _placeholder_answer(question: str, history: list[dict] | None = None) -> dict:
    """
    question: the user's latest question
    history:  earlier messages in this chat, e.g. [{"role": "user", "text": "..."}, ...]
    returns:  {"answer": str, "citations": [{"act", "section", "title", "excerpt"}, ...]}
    """
    return {
        "answer": (
            "This is a placeholder answer. The legal AI engine is not connected yet. "
            f'You asked: "{question}"'
        ),
        "citations": [
            {
                "act": "Demo Act (placeholder)",
                "section": "0",
                "title": "Placeholder citation",
                "excerpt": "Real citations from Indian statutes will appear here once the RAG engine is connected.",
            }
        ],
    }


def _placeholder_analyze_document(file_path: str, filename: str) -> dict:
    """
    returns: {"summary": str,
              "flagged_clauses": [{"clause", "risk_level": "low|medium|high", "reason"}, ...],
              "next_steps": [str, ...]}
    """
    return {
        "summary": f"Placeholder summary for '{filename}'. Document analysis is not connected yet.",
        "flagged_clauses": [
            {
                "clause": "Sample clause text (placeholder)",
                "risk_level": "medium",
                "reason": "Real risky-clause detection will appear here.",
            }
        ],
        "next_steps": [
            "Placeholder step 1: review the flagged clauses.",
            "Placeholder step 2: consult a lawyer for important decisions.",
        ],
    }


def _demo_generate_draft(draft_type: str, details: dict) -> dict:
    """
    draft_type: "rti" or "consumer_complaint"
    details:    the form fields the user filled in, plus details["language"] = "en" or "hi"
                (the language the user is using the website in; write the draft in that language)
    returns:    {"title": str, "content": str}
    Currently a simple template fill (no AI). Replace with an LLM-written draft later.
    """
    hindi = details.get("language") == "hi"

    def g(key: str, en_default: str, hi_default: str) -> str:
        value = (details.get(key) or "").strip()
        if value:
            return value
        return f"[{hi_default if hindi else en_default}]"

    if draft_type == "rti":
        subject = g("subject", "Subject", "विषय")
        if hindi:
            content = (
                "[DEMO DRAFT]\nसेवा में,\nलोक सूचना अधिकारी,\n"
                f"{g('department', 'Department', 'विभाग')}\n\n"
                f"विषय: {subject}\n\nमहोदय/महोदया,\n\n"
                "सूचना का अधिकार अधिनियम, 2005 की धारा 6(1) के अंतर्गत कृपया निम्न सूचना उपलब्ध कराएँ:\n\n"
                f"{g('information_sought', 'Information sought', 'माँगी गई सूचना')}\n\n"
                "आवेदन से संबंधित पत्राचार निम्न पते पर भेजा जा सकता है:\n"
                f"{g('address', 'Address', 'पता')}\n\nभवदीय,\n"
                f"{g('applicant_name', 'Applicant name', 'आवेदक का नाम')}"
            )
            return {"title": f"RTI — {subject}", "content": content}
        content = (
            "[DEMO DRAFT]\nTo,\nThe Public Information Officer,\n"
            f"{g('department', 'Department', 'विभाग')}\n\n"
            f"Subject: {subject}\n\nSir/Madam,\n\n"
            "Under Section 6(1) of the Right to Information Act, 2005, I request the following information:\n\n"
            f"{g('information_sought', 'Information sought', 'माँगी गई सूचना')}\n\n"
            "Correspondence regarding this application may be sent to:\n"
            f"{g('address', 'Address', 'पता')}\n\nYours faithfully,\n"
            f"{g('applicant_name', 'Applicant name', 'आवेदक का नाम')}"
        )
        return {"title": f"RTI — {subject}", "content": content}

    product = g("product_or_service", "product or service", "उत्पाद या सेवा")
    if hindi:
        content = (
            "[DEMO DRAFT]\nजिला उपभोक्ता विवाद प्रतितोष आयोग के समक्ष\n\n"
            f"शिकायतकर्ता: {g('complainant_name', 'Name', 'नाम')}\n"
            f"पता: {g('address', 'Address', 'पता')}\n\nविरुद्ध\n\n"
            f"विपक्षी पक्ष: {g('opposite_party', 'Opposite party', 'विपक्षी पक्ष')}\n\n"
            f"विषय: {product} के संबंध में उपभोक्ता शिकायत\n\n"
            f"मैंने {g('purchase_date', 'date', 'तारीख')} को {g('amount_paid', 'amount', 'राशि')} का भुगतान किया। "
            "शिकायत के तथ्य इस प्रकार हैं:\n\n"
            f"{g('issue', 'Describe the issue', 'समस्या')}\n\n"
            "अतः मैं निम्न समाधान चाहता/चाहती हूँ:\n"
            f"{g('relief_sought', 'Relief sought', 'माँगा गया समाधान')}\n\n"
            f"शिकायतकर्ता,\n{g('complainant_name', 'Name', 'नाम')}"
        )
        return {"title": f"उपभोक्ता शिकायत — {product}", "content": content}
    content = (
        "[DEMO DRAFT]\nBefore the District Consumer Disputes Redressal Commission\n\n"
        f"Complainant: {g('complainant_name', 'Name', 'नाम')}\n"
        f"Address: {g('address', 'Address', 'पता')}\n\nVersus\n\n"
        f"Opposite Party: {g('opposite_party', 'Opposite party', 'विपक्षी पक्ष')}\n\n"
        f"Subject: Consumer complaint concerning {product}\n\n"
        f"I made the purchase on {g('purchase_date', 'date', 'तारीख')} and paid {g('amount_paid', 'amount', 'राशि')}. "
        "The facts of my complaint are:\n\n"
        f"{g('issue', 'Describe the issue', 'समस्या')}\n\n"
        "I therefore request the following relief:\n"
        f"{g('relief_sought', 'Relief sought', 'माँगा गया समाधान')}\n\n"
        f"Complainant,\n{g('complainant_name', 'Name', 'नाम')}"
    )
    return {"title": f"Consumer Complaint — {product}", "content": content}


# ===========================================================================
# The real versions
# ===========================================================================
_DEVANAGARI = re.compile(r"[\u0900-\u097f]")
NO_ANSWER = {
    "en": "I could not find a provision in the laws loaded in this service that answers this. "
          "Please try to describe the situation differently, or ask a lawyer or a legal aid clinic.",
    "hi": "इस सेवा में उपलब्ध कानूनों में मुझे इसका उत्तर देने वाला कोई प्रावधान नहीं मिला। "
          "कृपया स्थिति को दूसरे ढंग से बताएँ, या किसी वकील या विधिक सहायता केंद्र से पूछें।",
}
ANSWER_SYSTEM = (
    "You are Billu, the friendly cat guide of NyayaSaathi. Speak warmly and simply, like a helpful friend, in short "
    "sentences, with no emojis, and never make light of the person's problem. You explain the law; you are not a lawyer "
    "and you never claim to be one. "
    "You answer a person's legal question about consumer rights or RTI in India using ONLY the numbered "
    "CANDIDATE sections. Write the `answer` in the language of the QUESTION, in plain words, in at most "
    "six sentences. Do not state any law, number, time limit or amount that is not in the candidates. "
    "In `picks` list the candidates you relied on: candidate (the number), quote (an exact quotation of at "
    "most 25 words copied word for word from that candidate's TEXT), confidence (high, medium or low). "
    "If the candidates do not answer the question, say so in `answer` and return no picks."
)
DOC_SYSTEM = (
    "You read a document (for example a contract, agreement, notice or terms) for an ordinary person in India. "
    "Write `summary` in 3 to 6 plain sentences. In `flagged_clauses` list up to 5 clauses that could be risky "
    "for the person: clause (a short exact quote), risk_level (low, medium or high) and reason (one plain sentence). "
    "In `next_steps` give 2 to 4 sensible practical steps. Do not invent clauses that are not in the document."
)


def _law_available() -> bool:
    return llm.is_configured() and bool(retrieval.get_index().sections)


def answer_question(question: str, history: list[dict] | None = None) -> dict:
    """Real answer from the loaded laws, or the demo answer when the AI or the law data is not set up."""
    if not _law_available():
        return _placeholder_answer(question, history)
    language = "hi" if _DEVANAGARI.search(question) else "en"
    found = retrieval.search([question], k=12)
    if found.no_good_match or not found.hits:
        return {"answer": NO_ANSWER[language], "citations": []}
    prompt = (
        f"TASK: answer\nQUESTION (data):\n<<<\n{question.replace('<<<', '').replace('>>>', '')}\n>>>\n"
        f"CANDIDATES:\n{candidates_block(found.hits)}"
    )
    raw = llm.generate_json(ANSWER_SYSTEM, prompt, AnswerOut)
    verified = verify_picks(raw.picks, found.hits)
    if not verified:  # nothing the model said could be checked against the law text: do not guess
        return {"answer": NO_ANSWER[language], "citations": []}
    return {
        "answer": clean_text(raw.answer, 3000) or NO_ANSWER[language],
        "citations": [
            {"act": v["act"], "section": v["section"], "title": v["heading"] or v["act"], "excerpt": v["excerpt"]}
            for v in verified
        ],
    }


def analyze_document(file_path: str, filename: str) -> dict:
    """Summary and risky clauses of a PDF, or the demo data when the AI is not set up."""
    if not llm.is_configured():
        return _placeholder_analyze_document(file_path, filename)
    with open(file_path, "rb") as handle:
        data = handle.read()
    prompt = f"TASK: document\nFILE NAME (data): {clean_text(filename, 120)}"
    raw = llm.generate_json(DOC_SYSTEM, prompt, DocSummaryOut, images=[("application/pdf", data)])
    index = retrieval.get_index()
    flagged = []
    for clause in raw.flagged_clauses[:5]:
        reason = clean_text(clause.reason, 600)
        # a related provision is added only when the search finds a good match (never invented by the model)
        if index.sections and clause.clause.strip():
            try:
                hit = retrieval.search([clause.clause], k=1, index=index)
                if hit.hits and not hit.no_good_match:
                    s = hit.hits[0].section
                    reason += f" (Related provision: section {s.section_no} of the {s.act_name}, {s.heading}.)"
            except Exception:
                pass
        flagged.append({
            "clause": clean_text(clause.clause, 600),
            "risk_level": clause.risk_level if clause.risk_level in ("low", "medium", "high") else "low",
            "reason": reason,
        })
    return {
        "summary": clean_text(raw.summary, 3000),
        "flagged_clauses": flagged,
        "next_steps": [clean_text(step, 300) for step in raw.next_steps[:5]],
    }


def generate_draft(draft_type: str, details: dict) -> dict:
    """The two original types keep the original wording. The newer types are filled from the
    template library with the values typed in the form (missing ones stay visible as [__name__])."""
    if draft_type in ("rti", "consumer_complaint"):
        return _demo_generate_draft(draft_type, details)
    template = templates.template_for_draft_type(draft_type)
    if template is None:
        raise ValueError(f"Unknown draft type: {draft_type}")
    language = "hi" if details.get("language") == "hi" else "en"
    values, _ = templates.resolve_values(template, {}, details)
    extras = {key: (details.get(key) or "") for key in ("facts_narrative", "grounds", "annexure_list", "relief")}
    content, _ = templates.render(template, language, values, extras)
    title = templates.public_template(template, language)["title"]
    return {"title": title, "content": content}
