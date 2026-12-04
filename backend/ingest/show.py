"""Print one stored section in full, to compare with the official text.

    python -m ingest.show cpa2019 12A
    python -m ingest.show itact2000 "2(za)"
"""
from __future__ import annotations

import argparse
import sys

from ingest.textutil import safe_console


def main(argv: list[str] | None = None) -> int:
    safe_console()
    parser = argparse.ArgumentParser(prog="python -m ingest.show", description=__doc__.split("\n\n")[0])
    parser.add_argument("act", help="Act code, e.g. cpa2019")
    parser.add_argument("section", help='section number, e.g. 12A, "2(7)" or Schedule-1')
    args = parser.parse_args(argv)

    from sqlalchemy import select

    from ingest.load import open_database
    from app.models import LawAct, LawSection

    Session = open_database()
    with Session() as session:
        row = session.execute(
            select(LawAct, LawSection)
            .join(LawSection, LawSection.act_id == LawAct.id)
            .where(LawAct.code == args.act, LawSection.section_no == args.section)
        ).first()
        if row is None:
            print(f"No section '{args.section}' in '{args.act}'.")
            return 1
        act, sec = row
        print(f"{act.short_name}, section {sec.section_no}: {sec.heading}")
        if sec.chapter:
            print(sec.chapter)
        flags = []
        if sec.needs_review:
            flags.append("NEEDS REVIEW")
        if sec.source_method != "regex":
            flags.append(f"source: {sec.source_method}")
        if flags:
            print("[" + ", ".join(flags) + "]")
        print()
        print(sec.text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
