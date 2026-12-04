r"""Fill the lawyer directory ("Find a lawyer") from a spreadsheet saved as CSV.

    python -m ingest.lawyers path\to\lawyers.csv            check the file and load it
    python -m ingest.lawyers path\to\lawyers.csv --check    only check it, change nothing
    python -m ingest.lawyers --template                     print an empty file with the right columns

Columns (first row is the header; list columns use ; between items):
  name, specialties, city, state, years_experience, languages, phone, email, website, address, bio,
  lat, lon, coords_exact, bar_council_no, source, verified

  specialties   keys from app/config_data/lawyer_options.yaml, e.g.  consumer;rti
  languages     English names, e.g.  Hindi;English
  lat, lon      only if you really know them. coords_exact = yes only if they are the office itself
  source        where YOU got the entry (for example "State Bar Council directory, March 2026")
  verified      yes only after a person has checked the entry

Rules: use only information the lawyer has made public or agreed to share, never scrape or guess contact details, and
never mark an entry verified that nobody checked. A row with a problem is skipped and listed; the rest still load.
Loading again updates an entry with the same name and city.
"""
import argparse
import csv
import sys

COLUMNS = [
    "name", "specialties", "city", "state", "years_experience", "languages", "phone", "email", "website",
    "address", "bio", "lat", "lon", "coords_exact", "bar_council_no", "source", "verified",
]


def read_csv(path: str) -> tuple[list[dict], list[str]]:
    """Returns (clean rows, problems). Nothing is written to the database here."""
    from app.services.lawyers import RowProblem, clean_row

    rows, problems = [], []
    with open(path, newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        missing = [c for c in ("name", "specialties", "city") if c not in (reader.fieldnames or [])]
        if missing:
            return [], [f"the file has no column named: {', '.join(missing)}"]
        for number, raw in enumerate(reader, start=2):  # row 1 is the header
            try:
                rows.append(clean_row(raw))
            except RowProblem as exc:
                problems.append(f"row {number} ({(raw.get('name') or '?')[:40]}): {exc}")
    return rows, problems


def upsert(db, rows: list[dict]) -> dict:
    from sqlalchemy import func, select

    from app.models import Lawyer

    added = updated = 0
    for data in rows:
        existing = db.scalar(
            select(Lawyer).where(func.lower(Lawyer.name) == data["name"].lower(), func.lower(Lawyer.city) == data["city"].lower())
        )
        if existing is None:
            db.add(Lawyer(**data))
            added += 1
        else:
            for key, value in data.items():
                setattr(existing, key, value)
            existing.active = True
            updated += 1
    db.commit()
    return {"added": added, "updated": updated}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("file", nargs="?")
    parser.add_argument("--check", action="store_true", help="only check the file")
    parser.add_argument("--template", action="store_true", help="print an empty file with the right columns")
    args = parser.parse_args(argv)
    if args.template:
        print(",".join(COLUMNS))
        return 0
    if not args.file:
        parser.print_help()
        return 0
    rows, problems = read_csv(args.file)
    for line in problems:
        print("SKIPPED:", line)
    print(f"{len(rows)} usable row(s), {len(problems)} skipped.")
    if args.check or not rows:
        return 1 if problems and not rows else 0
    from app.database import Base, SessionLocal, engine

    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        print(upsert(db, rows))
    return 0


if __name__ == "__main__":
    sys.exit(main())
