"""Invented sample documents for the ingestion tests. This is NOT real law: it is a fictional
"Example Trade Act, 2000" written only to copy the layout of Indian Acts (index, chapters, headings
that end in '.—', definitions, provisos, schedules)."""

SAMPLE_ACT = """THE EXAMPLE TRADE ACT, 2000
ARRANGEMENT OF SECTIONS
SECTIONS
CHAPTER I
PRELIMINARY
1. Short title and commencement.
2. Definitions.
CHAPTER II
WEIGHTS AND PRICES
3. Price to be marked on packages.
3A. Penalty for marking a higher
price.
4. Powers of inspectors.
5. Complaint to the Authority.
THE SCHEDULE
THE EXAMPLE TRADE ACT, 2000
ACT NO. 1 OF 2000
An Act to make invented rules for a fictional market.
BE it enacted as follows:—
CHAPTER I
PRELIMINARY
1. Short title and commencement.—(1) This Act may be called the Example Trade Act, 2000.
(2) It extends to the whole of the fictional country.
2. Definitions.—(1) In this Act, unless the context otherwise requires,—
(1) “package” means a wrapped item offered for sale;
(2) “maximum retail price” means the highest price, inclusive of all taxes, that
may be printed on a package;
(3) “trader” means any person who sells packages.
Explanation.—A person who only carries packages is not a trader.
CHAPTER II
WEIGHTS AND PRICES
3. Price to be marked on packages.—Every trader shall mark the maximum retail price on each package.
Provided that a trader may mark a lower price.
3A. Penalty for marking a higher
price.—Whoever sells a package at a price above the maximum retail price printed on it shall pay a fine.
4. Powers of inspectors.—An inspector may enter any shop during working hours.
5. Complaint to the Authority.—Any buyer may complain to the Authority about a price above the printed price.
THE SCHEDULE
[See section 3A]
Maximum fine table follows here.
"""

# Alphabetical definitions, with an inserted clause (ha), a (za), and a numbered sub-section afterwards.
ALPHA_DEFS_ACT = """ARRANGEMENT OF SECTIONS
1. Short title.
2. Definitions.
1. Short title.—This Act may be called the Example Data Act, 2001.
2. Definitions.—(1) In this Act, unless the context otherwise requires,—
(a) “access” means gaining entry to a system;
(b) “agency” means any body that
(i) holds data; or
(ii) processes data;
(c) “record” means data kept in any form;
(d) [Omitted.]
(e) [Omitted.]
(g) “gate” means an entry point;
(h) “hash” means a fixed length code;
(ha) “hash function” means a rule that makes a hash;
(i) “identity” means a unique name;
(j) “joint data” means data held by two bodies.
(2) Words and expressions used and not defined in this Act shall have the same meaning as in other laws.
"""

# Rules with no index at all
RULES_NO_INDEX = """THE EXAMPLE PACKAGING RULES, 2005
1. Short title and commencement.—(1) These rules may be called the Example Packaging Rules, 2005.
2. Definitions.—In these rules, unless the context otherwise requires,—
(a) “label” means a printed tag on a package;
(b) “batch” means goods made together.
3. Declarations on package.—Every package shall carry a label showing the maximum retail price.
3A. Language of label.—The label shall be in a language that buyers understand.
4. Penalty.—Any breach of these rules shall be punished as the Example Trade Act, 2000 provides.
THE FIRST SCHEDULE
[See rule 3]
Declarations to be shown.
THE SECOND SCHEDULE
Forms to be used.
"""


def big_act(n_sections: int, skip: tuple[int, ...] = ()) -> str:
    """An invented Act with n numbered sections, to test the percentage limit. `skip` removes sections
    from the body only (they stay in the index), which makes them 'missing'."""
    index = ["ARRANGEMENT OF SECTIONS", "SECTIONS"]
    body = ["THE BIG EXAMPLE ACT, 2010", "BE it enacted as follows:—"]
    for i in range(1, n_sections + 1):
        index.append(f"{i}. Heading number {i}.")
        if i not in skip:
            body.append(f"{i}. Heading number {i}.—This is the invented text of section {i}, long enough to pass the length check.")
    return "\n".join(index + body) + "\n"





// this function is for making pdf
def make_pdf(path, pages: list[str]) -> None:
    """Writes a small text PDF, one string per page, with PyMuPDF."""
    import pymupdf

    doc = pymupdf.open()
    for text in pages:
        page = doc.new_page()
        y = 60
        for line in text.split("\n"):
            page.insert_text((50, y), line, fontsize=10)
            y += 14
    doc.save(str(path))
    doc.close()
