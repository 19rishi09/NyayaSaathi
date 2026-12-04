# Law data loader (`backend/ingest/`)

Turns the official PDFs of Acts and Rules into clean, checked rows in your Neon database, so that the app can later
find the exact section that applies to a problem. Adding another Act is one command.

It is a command-line tool. The web app only *reads* the finished `law_acts` / `law_sections` tables (and reuses this folder's small `embeddings.py`, `http.py` and `textutil.py` helpers so that questions and stored sections are embedded the same way). It never reads PDFs.

```
official PDF ──> extract ──> sectionize ──> validate ──> load ──> (embed)
 (you download)  clean text   split into     compare with   save to   vectors for
                              sections       the index,     Neon      search by
                                             write report             meaning
```

- **extract**: text from the PDF; removes page headers, footers, page numbers, Gazette lines and Hindi lines; joins words split across lines.
- **sectionize**: reads the "Arrangement of sections" list, then cuts the body at each section. Keeps chapters, provisos, explanations, schedules. A "Definitions" section also gets one extra row per defined term (for example `2(7)`).
- **validate**: compares what it found with the official list (missing / extra / out of order), flags suspicious lengths, and writes `reports/<code>.md` with a random sample for you to check by eye. **More than 2% mismatch = failure, nothing is loaded.**
- **load**: saves to the database. Safe to repeat (it never makes duplicates).
- **embed** (optional): computes a vector for each section, cached on disk.

---

## 1. One-time setup (Windows, VS Code terminal)

Run these in the **backend** folder, with your backend `venv` (the same one you use for the server):

```
cd backend
venv\Scripts\python.exe -m pip install -r requirements-ingest.txt
venv\Scripts\python.exe -m ingest.run --status
```

`--status` shows which PDFs you still need and what is already in the database. The two new tables
(`law_acts`, `law_sections`) are created automatically the next time the backend starts, or by the loader itself.
Nothing existing is changed.

> Mac/Linux: use `venv/bin/python` instead of `venv\Scripts\python.exe`.

## 2. Load your first Act (example: `cpa2019`)

### a) Download the official PDF (a human step)
Open the official site, search the title, and download the **English text PDF** (not a scan, not a photo).
Save it with exactly this name:

```
backend\ingest\pdfs\cpa2019.pdf
```

Where to look (the tool does not download anything; it only tells you where to look):

| Code | Document | Tier | PDF file name |
|---|---|---|---|
| `cpa2019` | The Consumer Protection Act, 2019 | 1 | `cpa2019.pdf` |
| `rti2005` | The Right to Information Act, 2005 | 1 | `rti2005.pdf` |
| `lma2009` | The Legal Metrology Act, 2009 | 1 | `lma2009.pdf` |
| `lmpc2011` | The Legal Metrology (Packaged Commodities) Rules, 2011 | 1 | `lmpc2011.pdf` |
| `itact2000` | The Information Technology Act, 2000 | 1 | `itact2000.pdf` |
| `bns2023` | The Bharatiya Nyaya Sanhita, 2023 | 2 | `bns2023.pdf` |
| `ecom2020` | The Consumer Protection (E-Commerce) Rules, 2020 | 2 | `ecom2020.pdf` |
| `ica1872` | The Indian Contract Act, 1872 | 2 | `ica1872.pdf` |
| `mva1988` | The Motor Vehicles Act, 1988 | 2 | `mva1988.pdf` |

Official sources: **India Code** (https://www.indiacode.nic.in) or the **Legislative Department**
(https://legislative.gov.in). These two web addresses are listed in `sources.yaml` marked `verified: false`,
because nobody has checked them yet. Prefer the version that is **up to date with amendments** and note which one
you used.

### b) Record where it came from
Open `backend/ingest/sources.yaml` and fill in two lines for that Act:

```yaml
    source_url: https://...   # the exact page or file address you downloaded from
    as_on: 2024-01-31         # the "as on" date the official site shows for this text
    verified: true            # set true only after you have checked both lines
```

### c) Check it without touching the database
```
venv\Scripts\python.exe -m ingest.run --act cpa2019 --dry-run
```
This reads the PDF, runs every check and writes `backend\ingest\reports\cpa2019.md`. Open that file.

### d) Load it
```
venv\Scripts\python.exe -m ingest.run --act cpa2019
```
Run it again whenever you like: the second run says `unchanged` for every row.

### e) Compare with the official text (a human step)
Open the report and, for each of the 10 sample sections, compare the text **word for word** with the PDF
(tick the box in the report). To see any stored section in full:

```
venv\Scripts\python.exe -m ingest.show cpa2019 12A
venv\Scripts\python.exe -m ingest.show cpa2019 "2(7)"
```

### f) Try a search (no AI involved)
```
venv\Scripts\python.exe -m ingest.search "price above maximum retail price"
venv\Scripts\python.exe -m ingest.search "how long to reply" --act rti2005 --top 8
```
This is plain keyword scoring (BM25). If the section you expect is not near the top, look at that section's text.

### g) Everything at once
```
venv\Scripts\python.exe -m ingest.run --all --tier 1
```
Documents whose PDF is not downloaded yet are skipped with a note.

---

## 3. Command reference

| Command | What it does |
|---|---|
| `python -m ingest.run --status` | PDFs found / missing, and what is loaded (sections, definitions, embedded, to review) |
| `python -m ingest.run --act CODE [CODE ...]` | read, check, report, load |
| `python -m ingest.run --all [--tier N]` | the same for every document whose PDF is present |
| `--dry-run` | read, check and write the report; do not touch the database |
| `--embed` | after loading, compute the search vectors (needs the settings in section 6) |
| `--embed-limit N` | embed only N sections: use `3` to test your API key first |
| `--llm-fallback` | for sections the tool could not find, ask a language model to **copy** them (section 7) |
| `--debug-dump` | also write the cleaned text to `reports\<code>.cleaned.txt` so you can see what the tool saw |
| `--force` | load even though the check failed (not recommended) |
| `--keep-extra` | do not delete rows for sections that are no longer found |
| `--seed N` | choose the random sample (default: stable per Act) |
| `python -m ingest.show CODE SECTION` | print one stored section in full |
| `python -m ingest.review --list` / `python -m ingest.review CODE SECTION --approve` | list sections that need a human check / record that you checked one (see section 7) |
| `python -m ingest.search "words" [--act CODE] [--top N] [--no-definitions]` | keyword search |

Exit codes of `ingest.run`: `0` fine, `1` a document failed the check, `2` the PDF is missing (single `--act`),
`3` another problem (unreadable PDF, database, `sources.yaml`).

---

## 4. Reading a validation report

```
## Result: PASSED   (or FAILED, with the reasons listed)
| Entries in the official index               | 120 |   what the PDF's own "Arrangement of sections" lists
| Sections and schedules found                | 119 |   what the tool cut out of the body
| Definition rows (one per defined term)      |  47 |   extra rows from the Definitions section, not counted above
| Missing (in the index, not in the text)     |   1 |
| Extra (in the text, not in the index)       |   0 |
| Out of order                                |   0 |
| Mismatch                                    | 0.8% (limit 2%)
```

| Line | Meaning | What to do |
|---|---|---|
| **Missing** | The index lists a section the tool could not find in the body | Look at that section in the PDF. Run `--debug-dump` and search `reports\<code>.cleaned.txt` for its number. See Troubleshooting |
| **Extra** | Something looks like a section but is not in the index | Often a new section added by amendment, or a numbered list. If it is a real section it must be added by fixing the index parse |
| **Out of order** | A section appears before the previous one | The page order may be scrambled (two-column pages). Look at the debug dump |
| **Very short** | Less than 20 characters | Often fine ("Omitted"). Check one |
| **Very long** | More than 15,000 characters | The next section may not have been recognised, so two were joined |
| **Mismatch** | (missing + extra + out of order) divided by index entries | Over 2% means the document is **not loaded** |

A passed report only proves the section **numbers** match the official list. It cannot prove the **words** are right.
That is why the report asks you to compare 10 random sections word for word.

---

## 5. Adding a new Act or Rules

1. Add an entry to `sources.yaml` (copy an existing one; `code` is a short id of letters and digits).
2. Put the PDF in `backend\ingest\pdfs\`.
3. `venv\Scripts\python.exe -m ingest.run --act <code> --dry-run`, read the report, then run without `--dry-run`.

If the PDF has no "Arrangement of sections" list (common for Rules), add `require_index: false` to its entry. The tool
then cannot prove nothing is missing, so compare the number of rules with the official PDF yourself.
If the index has another title, for example "CONTENTS", add `index_markers: ['^\s*CONTENTS\s*$']`.
If every page has a footer line the tool does not remove, add `strip_patterns: ['^My Footer Text.*$']`.

---

## 6. Search vectors (`--embed`) and the language model: settings

Put these in `backend/.env` (they are listed, empty, in `.env.example`):

```
GEMINI_API_KEY=your key from Google AI Studio
EMBEDDING_MODEL=the embedding model name from Google's current documentation
LLM_MODEL=a model name from Google's current documentation        (only for --llm-fallback)
```

Model names are deliberately **not** pre-filled: they change, so copy the current ones from Google's documentation.
For trying everything without internet, set `EMBEDDING_PROVIDER=fake` (vectors made from word hashes; fine for tests,
useless for real search).

- Vectors are saved in `backend\ingest\cache\` keyed by a hash of the text, so running again, or running after a
  rate-limit stop, never pays twice. If the free tier answers "too many requests" (429) the tool waits and retries.
- A section whose text changes automatically gets a new vector next time.
- **Important:** the web requests to Google were written from Google's public description and could **not** be run
  from the environment where this tool was built. Before a big run do `--embed-limit 3`. If it says the answer had an
  "unexpected shape", compare `ingest/embeddings.py` with the current Google documentation.

## 7. The language-model fallback (`--llm-fallback`)

Only for sections the normal method could not find. The model may only **copy**: its answer is accepted only if the
text appears word for word (ignoring spaces) in the document, so it cannot invent or "improve" law. Accepted rows are
stored with `source_method = llm` and `needs_review = true`, and show up in `--status` under "to review". A human must
check each one. Not used unless you add the flag. **The website's case engine and chat do not cite a model-recovered section until you approve it**: compare it with the official text (`python -m ingest.show CODE SECTION`), then run `python -m ingest.review CODE SECTION --approve`.

---

## 8. What is stored

`law_acts`: one row per document: `code`, names, `year`, `kind` (`act` or `rules`), `source_url`, `as_on`,
`section_count` (sections and schedules only, **not** the per-term definition rows), `loaded_at`.

`law_sections`: one row per section, schedule or defined term:

| Column | Example | Notes |
|---|---|---|
| `section_no` | `12A`, `2(7)`, `Schedule-1` | unique within an Act |
| `parent_no` | `2` | only for definition rows; the whole Definitions section is also stored as `2` |
| `heading` | `Short title` | text before the first `.—` after the number. For a definition row: the defined term |
| `chapter` | `CHAPTER II – CONSUMER PROTECTION COUNCILS` | empty if the Act has none |
| `text` | | the section text, wrapped lines joined, clauses on separate lines |
| `embedding` | a list of numbers | empty until `--embed` |
| `source_method` | `regex` or `llm` | |
| `needs_review` | `true` | set for very short or very long sections and for every `llm` row |

Schedules are stored as `Schedule-1`, `Schedule-2`: "THE FIRST SCHEDULE" and "SCHEDULE I" both become `Schedule-1`;
a lone "THE SCHEDULE" is `Schedule-1`.

---

## 9. Troubleshooting

| What you see | Likely cause | What to do |
|---|---|---|
| `has no readable text ... scanned image` | The PDF is a picture of a page | Download the text version from the official site. This tool does not do OCR |
| `no 'Arrangement of sections' list was found` | The PDF has no such list, or calls it something else | Set `require_index: false` (no list at all) or `index_markers` (other title) in `sources.yaml` |
| Many sections **missing** | Headings in this PDF do not end with `.—` or `.-`, or the index and the body number sections differently | `--debug-dump`, open `reports\<code>.cleaned.txt`, search for a missing number and look at how its line really starts. Send me that line and the first lines of the report and I will adjust the pattern |
| One or two missing | A heading wrapped over more than three lines, or a damaged line | Try `--llm-fallback`, or fix by hand and ask for help |
| **Extra** sections you cannot explain | Page footnotes starting with a number and a dash | Add a `strip_patterns` entry for the footnote style |
| Text contains `Subs. by Act ...` footnote lines | Amended Acts print amendment footnotes at the bottom of pages | They end up inside a section's text. Add a `strip_patterns` entry for those lines, or accept and note it in the report |
| Hindi text appears | Mixed-language line | The tool drops lines that are mostly Hindi; a mixed line stays |
| `database not reachable` | `DATABASE_URL` in `.env`, internet, or Neon asleep | Open the Neon console, check `.env`, run again |
| `EMBEDDING_MODEL is empty` | Settings missing | Section 6 |
| `Missing required setting 'DATABASE_URL'` | You are not in the `backend` folder, or `.env` is missing | `cd backend`, check `.env` |

## 10. Known limits (honest list)

- Never tested on the real PDFs yet: they have to be downloaded by a person. It is tested on invented documents
  that copy the standard layout of Indian Acts (index, chapters, `.—` headings, definitions, schedules). Real PDFs
  may contain layouts that need a small pattern change. The validation report is what tells you.
- A heading that is printed beside the section (marginal note) instead of before the text is not supported.
- Hyphenated words that really contain a hyphen at the end of a line (for example "non-" then "refundable") are
  joined into one word.
- Amendment footnotes at the bottom of pages are not removed automatically (see above).
- No OCR for scanned PDFs.

## 11. Human tasks (these cannot be done by the tool)

- [ ] Download each PDF from the official site
- [ ] Fill `source_url` and `as_on` in `sources.yaml` and set `verified: true`
- [ ] Spot-check the 10 sample sections of every Act word for word, tick the boxes in the report
- [ ] Look at every row marked `needs_review`
- [ ] Get a free Gemini API key (only for `--embed` and `--llm-fallback`)

## 12. Tests

```
venv\Scripts\python.exe -m pip install -r requirements-dev.txt
venv\Scripts\python.exe -m pytest -q
```
They use invented text, run offline, and use a temporary database (SQLite) unless you set `TEST_DATABASE_URL`
(for example a separate Neon branch). They never touch your real data.

---

## 13. How the app uses this data

The case engine and the chat search the `law_sections` table (keywords plus, if vectors exist, meaning) and may cite **only**
sections found there, after checking that each quotation really appears in the section text. Things to know:

- **Load the law first, then switch the AI on.** Without sections the chat keeps its old demo answers and the case
  analysis abstains ("we could not find a provision ... so we will not guess").
- **Vectors must match.** Load with the same `EMBEDDING_MODEL` / `EMBEDDING_PROVIDER` the app uses for questions. If the
  sizes differ the app ignores the vectors and uses keywords only (it never mixes the two). With `LLM_PROVIDER=fake` the app
  embeds questions with the offline fake embedder.
- **New Acts appear without a restart**: the running app re-reads the table every 10 minutes.
- **Definition rows** (`2(7)`) can be cited on their own; the whole Definitions section (`2`) is a candidate too.
- **Try it with no PDFs:** `python -m ingest.seed_demo` loads a few **DEMO placeholder sections** (not real law; the Act is
  called "DEMO law (placeholder text, not real law)") through this same loader. With `LLM_PROVIDER=fake` the app loads them by
  itself on first start. Remove them before real use: `python -m ingest.seed_demo --remove`.
