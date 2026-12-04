"""List the sections that need a human check, and approve them once you have compared them with the official text.

    python -m ingest.review --list                      every section marked NEEDS REVIEW
    python -m ingest.review --list --act cpa2019
    python -m ingest.review cpa2019 12A --approve       you have compared 12A word for word and it is right

Why it matters: a section recovered by the language model (`--llm-fallback`) is NOT used by the website's
case engine or chat until you approve it here. Very short or very long sections found by the normal method are
flagged too, but those are still used (their text is copied from the PDF as it is).
Look at a section first:  python -m ingest.show cpa2019 12A
"""
from __future__ import annotations

import argparse
import sys

from ingest.textutil import safe_console


def main(argv: list[str] | None = None) -> int:
    safe_console()
    parser = argparse.ArgumentParser(prog="python -m ingest.review", description=__doc__.split("\n\n")[0])
    parser.add_argument("act", nargs="?", help="Act code, e.g. cpa2019 (with a section and --approve)")
    parser.add_argument("section", nargs="?", help='section number, e.g. 12A or "2(7)"')
    parser.add_argument("--list", action="store_true", help="show every section marked NEEDS REVIEW")
    parser.add_argument("--act", dest="only_act", help="with --list: only this Act")
    parser.add_argument("--approve", action="store_true", help="mark the section as checked by a person")
    args = parser.parse_args(argv)

    from sqlalchemy import select

    from app.models import LawAct, LawSection
    from ingest.load import open_database

    Session = open_database()
    with Session() as session:
        if args.list:
            stmt = (
                select(LawAct.code, LawSection.section_no, LawSection.heading, LawSection.source_method, LawSection.text)
                .join(LawAct, LawAct.id == LawSection.act_id)
                .where(LawSection.needs_review.is_(True))
                .order_by(LawAct.code, LawSection.id)
            )
            if args.only_act:
                stmt = stmt.where(LawAct.code == args.only_act)
            rows = session.execute(stmt).all()
            if not rows:
                print("Nothing needs review.")
                return 0
            for code, number, heading, method, text in rows:
                used = "not used until approved" if method == "llm" else "used"
                print(f"[{code}] section {number}: {heading[:60]}   source: {method}, {len(text)} characters, {used}")
            print(f"\n{len(rows)} section(s). Compare each with the official text, then: python -m ingest.review CODE SECTION --approve")
            return 0

        if not (args.act and args.section and args.approve):
            parser.print_help()
            return 0
        row = session.scalar(
            select(LawSection)
            .join(LawAct, LawAct.id == LawSection.act_id)
            .where(LawAct.code == args.act, LawSection.section_no == args.section)
        )
        if row is None:
            print(f"No section '{args.section}' in '{args.act}'.")
            return 1
        row.needs_review = False
        session.commit()
        print(f"{args.act} section {args.section}: approved.")
    try:  # a running app in this same process would pick it up; others reload within 10 minutes
        from app.services import retrieval

        retrieval.invalidate()
    except Exception:  # noqa: BLE001
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
