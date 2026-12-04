"""DEMO law text, so the case flow can be tried before the real Acts are loaded.

!!  EVERY LINE HERE IS PLACEHOLDER TEXT WRITTEN FOR TESTING. IT IS NOT THE TEXT OF ANY REAL LAW.  !!
The Act is called "DEMO law (placeholder text, not real law)" and every section starts with a
[DEMO PLACEHOLDER] marker, so it cannot be mistaken for real citations.

It goes in through the same loader as the real Acts (ingest/load.py) and gets fake search vectors, so
the whole flow works offline. Remove it before real use:  python -m ingest.seed_demo --remove  (this also removes the fictional demo lawyers)

Run:  python -m ingest.seed_demo
"""
import sys

MARK = "[DEMO PLACEHOLDER, NOT REAL LAW]"
DEMO_CODE = "demo"
DEMO_NAME = "DEMO law (placeholder text, not real law)"
DEMO_SECTIONS = [
    ("1", "Price above the printed maximum price",
     "A seller must not charge a buyer more than the maximum retail price printed on a packaged product. Selling above the printed price is an unfair trade practice."),
    ("2", "Refund of the price paid",
     "A buyer who has paid for goods that are not as promised may ask the seller for a refund of the price paid."),
    ("3", "Defective goods",
     "If goods are defective, the buyer may ask the seller to repair them, replace them or return the price paid."),
    ("4", "Complaint to the consumer commission",
     "A consumer may file a complaint about an unfair trade practice, defective goods or a deficiency in service with the consumer commission."),
    ("5", "Reply to a request for information",
     "A public authority must reply to a request for information within the time set by law."),
    ("6", "First appeal when there is no reply",
     "A person who gets no reply to a request for information, or is not satisfied with the reply, may make a first appeal to the senior officer named by the authority."),
    ("7", "Declaration of the retail price on packaged goods",
     "A packaged commodity must carry a declaration of the retail price on its package."),
    ("8", "Cheating through electronic payment",
     "Cheating a person by using a computer or a phone to take their money, for example through a fake payment link or call, is an offence."),
]


def demo_records():
    from ingest.sectionize import SectionRecord

    return [SectionRecord(section_no=n, heading=h, text=f"{MARK} {t}") for n, h, t in DEMO_SECTIONS]


def demo_source():
    from ingest.sources import Source

    # year 0 on purpose: there is no real year, and the column cannot be empty
    return Source(code=DEMO_CODE, short_name=DEMO_NAME, full_name=DEMO_NAME, year=0, kind="act", tier=0, pdf="demo.pdf")


def seed(db, embed: bool = True) -> dict:
    """Loads the demo Act through the normal loader. With embed=True the vectors come from the offline
    fake embedder, which is what the app also uses for questions when LLM_PROVIDER=fake."""
    from sqlalchemy import select

    from app.models import LawAct, LawSection
    from app.services import retrieval
    from ingest.embeddings import FakeEmbedder, embedding_text
    from ingest.load import load_act

    stats = load_act(db, demo_source(), demo_records())
    if embed:
        act = db.scalar(select(LawAct).where(LawAct.code == DEMO_CODE))
        rows = list(db.scalars(select(LawSection).where(LawSection.act_id == act.id)))
        vectors = FakeEmbedder().embed([embedding_text(act.short_name, r.section_no, r.heading, r.text) for r in rows])
        for row, vector in zip(rows, vectors):
            row.embedding = vector
        db.commit()
    retrieval.invalidate()
    return stats.__dict__


def remove(db) -> int:
    from sqlalchemy import select

    from app.models import LawAct
    from app.services import retrieval

    act = db.scalar(select(LawAct).where(LawAct.code == DEMO_CODE))
    if act is None:
        return 0
    db.delete(act)
    db.commit()
    retrieval.invalidate()
    return 1


# ---------- fictional lawyers for the "Find a lawyer" page ----------
# Made-up names, no phone numbers, example.com e-mail addresses. Every entry is marked source "demo" so the website
# shows "Demo listing (fictional)". Positions are the centre of each city, not any office (coords_exact is False).
DEMO_LAWYERS = [
    ("Adv. Demo Asha (fictional)", "consumer;rti", "Mathura", "Uttar Pradesh", 12, "Hindi;English", 27.4924, 77.6737),
    ("Adv. Demo Bharat (fictional)", "consumer;civil", "Mathura", "Uttar Pradesh", 7, "Hindi", 27.4924, 77.6737),
    ("Adv. Demo Chitra (fictional)", "cyber;criminal", "Agra", "Uttar Pradesh", 15, "Hindi;English", 27.1767, 78.0081),
    ("Adv. Demo Dev (fictional)", "consumer;banking", "Delhi", "Delhi", 22, "Hindi;English;Punjabi", 28.6139, 77.2090),
    ("Adv. Demo Esha (fictional)", "family;property", "Lucknow", "Uttar Pradesh", 9, "Hindi;Urdu", 26.8467, 80.9462),
    ("Adv. Demo Farhan (fictional)", "rti;general", "Lucknow", "Uttar Pradesh", 18, "Hindi;Urdu;English", 26.8467, 80.9462),
    ("Adv. Demo Gita (fictional)", "consumer;motor", "Jaipur", "Rajasthan", 5, "Hindi;English", 26.9124, 75.7873),
    ("Adv. Demo Harsh (fictional)", "labour;corporate", "Delhi", "Delhi", 11, "English;Hindi", 28.6139, 77.2090),
]


def seed_lawyers(db) -> dict:
    from app.services.lawyers import clean_row
    from ingest.lawyers import upsert

    rows = [
        clean_row({
            "name": n, "specialties": sp, "city": c, "state": st, "years_experience": y, "languages": lg,
            "email": "demo@example.com", "bio": "A fictional entry used to try out the page. It is not a real person.",
            "lat": la, "lon": lo, "coords_exact": "no", "source": "demo", "verified": "no",
        })
        for n, sp, c, st, y, lg, la, lo in DEMO_LAWYERS
    ]
    return upsert(db, rows)


def remove_lawyers(db) -> int:
    from sqlalchemy import select

    from app.models import Lawyer

    rows = list(db.scalars(select(Lawyer).where(Lawyer.source == "demo")))
    for row in rows:
        db.delete(row)
    db.commit()
    return len(rows)


if __name__ == "__main__":
    from app.database import Base, SessionLocal, engine

    Base.metadata.create_all(bind=engine)
    with SessionLocal() as session:
        if "--remove" in sys.argv:
            print("removed law:", "yes" if remove(session) else "nothing to remove", "| removed demo lawyers:", remove_lawyers(session))
        else:
            print(seed(session), seed_lawyers(session))
