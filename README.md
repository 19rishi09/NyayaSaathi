# NyayaSaathi

**A multilingual, citation-grounded AI legal assistant for Indian citizens.**
NyayaSaathi helps people understand their rights under the *Consumer Protection Act, 2019* and the *Right to Information Act, 2005* in plain language (English and Hindi), summarise legal documents, build a case from their own proof, and draft RTI applications and consumer complaints.

> NyayaSaathi provides legal **information**, not legal advice.

GLA University, Mathura · B.Tech (CSE) Final Year Project 2026-27 · Group 335

---

## Contents
1. [Features](#features)
2. [Tech stack](#tech-stack)
3. [Project structure](#project-structure)
4. [Setup: run it on your computer](#setup-run-it-on-your-computer)
5. [Environment variables](#environment-variables)
6. [Using the app](#using-the-app)
7. [API overview](#api-overview)
8. [Database (Neon)](#database-neon)
9. [Testing](#testing)
10. [Project status](#project-status)
11. [Law data: the ingest tool](#law-data-the-ingest-tool)
12. [The case engine (Cases screens)](#the-case-engine-cases-screens)
13. [Connecting the AI / RAG engine](#connecting-the-ai--rag-engine)
14. [Troubleshooting](#troubleshooting)
15. [Security notes](#security-notes)
16. [Deployment](#deployment)
17. [Team](#team)

See also: [Billu the mascot](#billu-the-mascot-and-voice) and [Find a lawyer](#find-a-lawyer-and-free-legal-help) (inside the case-engine and AI sections).

---

## Features
- **Accounts:** sign up, log in, log out. Every user sees only their own data.
- **Legal chat:** ask questions, keep a history, rename and delete conversations, copy answers, open citations, turn an answer into a draft.
- **Document analysis:** upload a text-based PDF (notice, agreement, reply) to get a summary, flagged clauses with risk levels, and next steps.
- **Billu, the mascot:** an orange tabby cat in an advocate's black coat and white bands, drawn for this project, who is the face of the chat. He greets you, answers (with the exact sections cited), looks thoughtful while he searches and sorry when the law has no answer, and can read answers aloud. A floating "Ask Billu" button on every page sends a quick question to the chat. He is an AI guide, never a lawyer, and says so.
- **Voice (English and Hindi):** speak a question with the microphone button and hear any answer read aloud. This uses the browser's own speech features, so nothing is sent to our server (note that Chrome and Edge may send the audio to their own speech service, which is why the app warns users not to speak private details) and the buttons only appear in browsers that support them (Chrome and Edge are best).
- **Find a lawyer:** search a directory by specialty, city, experience and language, see details and a map, and look at free legal help (legal services authorities and helplines) first. Nothing in the directory is invented: see [Find a lawyer](#find-a-lawyer-and-free-legal-help).
- **Cases (describe the problem, we do the rest):** write what happened in your own words, answer a few follow-up questions, upload photos or PDFs of your proof (the app reads them and you can correct what it read), then get the laws that apply with exact citations, a check of your proof against your claim, where to file, a ready draft (with your proof photos as annexures when you print) and step-by-step filing instructions. If nothing in the loaded law fits, it says so instead of guessing.
- **Guided drafting:** a step-by-step wizard for RTI applications and consumer complaints with a live preview. Edit, save, copy and download the result.
- **Profile page:** change your name, change your password (this signs you out on every other device), see your activity numbers, switch language and theme, download all your data as a JSON file, or permanently delete your account.
- **Command palette:** press **Ctrl + K** (**Cmd + K** on Mac) anywhere to jump to a page, start a chat or draft, switch language or theme, or search your chats and drafts by title.
- **Chat extras:** answers fade in word by word, and a search box filters your chat history once you have a few chats.
- **Print or save as PDF** from the draft editor: the printout contains only the letter.
- **Sidebar:** collapses to icons, expands over the page when you point at it, and can be pinned open with the menu button.
- **English and Hindi** interface, light and dark theme (follows your device on the first visit), works on phones.
- **Offline notice:** a banner tells you when the connection drops and a message appears when it returns.
- **Fast navigation:** data is pre-loaded in the background, so pages open instantly.

## Tech stack
| Part | Technology |
|---|---|
| Frontend | React 19 (JavaScript), Vite, Tailwind CSS 4, React Router 7 |
| Backend | Python 3.10+, FastAPI, SQLAlchemy 2, Pydantic |
| Database | **Neon** (serverless PostgreSQL) |
| Auth | bcrypt password hashing, JWT access tokens |
| AI (planned) | Retrieval-Augmented Generation: sentence-transformers, ChromaDB/FAISS, BM25, a reranker, a free-tier LLM API (Gemini or Groq) |

## Project structure
```
NyayaSaathi/
├── README.md
├── backend/
│   ├── .env.example              copy to .env and fill in
│   ├── requirements.txt          runtime packages
│   ├── requirements-dev.txt      test packages
│   ├── requirements-ingest.txt   packages for loading law data (not needed by the web app)
│   ├── ingest/                   command-line tool: official PDFs -> checked law sections in the database
│   │   ├── sources.yaml          the list of Acts and Rules (names, years, PDF file names)
│   │   ├── pdfs/                 put the downloaded official PDFs here
│   │   ├── reports/              one validation report per Act
│   │   └── README.md             step by step guide
│   ├── app/
│   │   ├── main.py               app start-up, CORS, health checks, error handling
│   │   ├── config.py             reads .env
│   │   ├── dburl.py              cleans and validates the Neon connection string
│   │   ├── database.py           database engine and sessions
│   │   ├── models.py             tables: users, chats, messages, documents, drafts, cases, case_evidence, law_acts, law_sections
│   │   ├── schemas.py            request and response shapes
│   │   ├── security.py           password hashing, JWT
│   │   ├── ratelimit.py          login attempt limiter
│   │   ├── routers/              auth.py, chat.py, documents.py, drafts.py
│   │   └── services/ai_service.py   << the only file the AI work needs to change
│   └── tests/                    about 185 automated tests
└── frontend/
    ├── .env.example              backend address
    ├── package.json
    ├── index.html
    └── src/
        ├── app/                  App.jsx, routes.jsx
        ├── pages/                Landing, Auth, Chat, Cases, NewCase, CaseDetail, Lawyers, Documents, DocumentDetail, Drafts, DraftWizard, DraftEditor
        ├── components/           AppShell, AppProvider (login state), dialogs, message bubbles
        ├── lib/api.js            all calls to the backend, plus data pre-loading
        ├── i18n/                 English and Hindi text
        └── index.css             styling
```

---

## Setup: run it on your computer

### What you need installed
| Tool | Check it with | Get it from |
|---|---|---|
| Python 3.10 or newer | `python --version` | https://www.python.org/downloads/ (tick **Add Python to PATH**) |
| Node.js 20.19 or newer (22 LTS recommended) | `node --version` | https://nodejs.org |
| A free Neon account | | https://neon.tech |

Open the project folder in **VS Code** and use its terminal (**Terminal → New Terminal**). You will need two terminals: one for the backend, one for the frontend.

### Step 1: Create your Neon database
1. Sign up at https://neon.tech and click **Create project**.
2. Name it (for example `nyayasaathi`). Choose the **region closest to you** (for India, Singapore is usually fastest). Keep the other defaults and create it.
3. On the project page click **Connect**.
4. In the dialog choose branch `main`, database `neondb` and role `neondb_owner`. Switch **Connection pooling** *off* (this gives a direct connection; the host will not contain `-pooler`).
5. Copy the connection string. It looks like this:
   ```
   
   ```
   If the dialog hides the password, click **Show password** before copying. Pasting the whole `psql '...'` command also works; the app extracts the address.

You do **not** create any tables. The backend creates them the first time it starts.

### Step 2: Make your secret key
This random text signs login tokens. Run:
```
python -c "import secrets; print(secrets.token_urlsafe(48))"
```
Copy the long text it prints.

### Step 3: Configure and start the backend (terminal 1)
```
cd backend
copy .env.example .env
```
Open `backend/.env` in VS Code and replace the two values (no quotes, no spaces around `=`), then save:
```
DATABASE_URL=<your Neon connection string>
SECRET_KEY=<your long random text>
```
The example file already sets `LLM_PROVIDER=fake`: the AI parts then give clearly labelled **demo** results, so everything can be shown without any AI key (see [The case engine](#the-case-engine-cases-screens) to switch to the real AI).

Then install and run. **Create the virtual environment only once.** If the `venv` folder already exists, skip the first line below (running it again while the backend is still open causes a `Permission denied ... venv\Scripts\python.exe` error on Windows, see Troubleshooting):
```
python -m venv venv
venv\Scripts\python.exe -m pip install -r requirements.txt
venv\Scripts\python.exe -m uvicorn app.main:app --reload
```
Wait for `Application startup complete`. On the very first start the backend connects to Neon and creates the tables. If your Neon project was idle it may take a few seconds to wake up; the backend retries automatically. Leave this terminal running.

**Check the database connection:** open http://localhost:8000/health/db in your browser. You should see:
```json
{"status":"ok","database":"postgresql"}
```

> **Mac / Linux:** use `cp` instead of `copy`, and `venv/bin/python` instead of `venv\Scripts\python.exe`.

### Step 4: Start the frontend (terminal 2)
```
cd frontend
copy .env.example .env
npm install
npm run dev
```
(If PowerShell blocks `npm`, use `npm.cmd install` and `npm.cmd run dev`.)

### Step 5: Open the app
Go to **http://localhost:5173**, click **Sign up**, and create an account. To see your data in the database, open your project in the Neon console and choose **Tables** (or **SQL Editor** and run `select * from users;`).

### Next time you start
```
# terminal 1
cd backend
venv\Scripts\python.exe -m uvicorn app.main:app --reload

# terminal 2
cd frontend
npm run dev
```
Stop either with `Ctrl+C`.

---

## Environment variables

### `backend/.env`
| Variable | Required | Meaning |
|---|---|---|
| `DATABASE_URL` | yes | Neon connection string (`postgresql://...`). SQLite is not accepted. |
| `SECRET_KEY` | yes | Random text, at least 32 characters, that signs login tokens. Changing it logs everyone out. |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | no | Login lifetime. Default `1440` (24 hours). |
| `CORS_ORIGINS` | no | Website addresses allowed to call the API, comma separated. Default is the local dev site. Add your deployed frontend URL. |
| `CORS_ORIGIN_REGEX` | no | Extra allowed origins as a pattern, for example `https://.*\.vercel\.app`. |
| `MAX_UPLOAD_MB` | no | Largest PDF accepted. Default `10`. |
| `UPLOAD_DIR` | no | Where PDFs and case proof files are stored. Default `backend/uploads`. |
| `LLM_PROVIDER` | no | `fake` (canned answers, no key, no internet: development and tests; a clearly labelled DEMO law is loaded) or `gemini` (real). See [The case engine](#the-case-engine-cases-screens). |
| `GEMINI_API_KEY` | for `gemini`, and for law-data embeddings | Free Google AI Studio key. Used by the case engine, chat and `python -m ingest.run --embed` / `--llm-fallback`. |
| `EMBEDDING_MODEL` | same | Embedding model name, copied from Google's current documentation (empty on purpose). The loader and the app must use the same one. |
| `LLM_MODEL`, `VISION_MODEL` | for `gemini` | Text model, and the model that reads photos and PDFs (defaults to `LLM_MODEL`). Copy the current names from Google's documentation. |
| `EMBEDDING_PROVIDER` | no | `gemini` (default) or `fake` (offline). With `LLM_PROVIDER=fake` the app always uses the fake one for questions, so load the law with `EMBEDDING_PROVIDER=fake` too if you want vector search offline. |
| `AI_RATE_LIMIT_PER_HOUR` | no | AI-using requests one user may make per hour (chat, documents, case steps). Default `60`. `0` turns the limit off. |
| `RETRIEVAL_MIN_BM25`, `RETRIEVAL_MIN_COSINE` | no | When a search counts as "a good match" (starting values `2.0` and `0.55`; calibrate them on your own questions). |

### `frontend/.env`
| Variable | Meaning |
|---|---|
| `VITE_API_URL` | Address of the backend. Default `http://localhost:8000`. Set to your deployed backend URL for production builds. |

---

## Using the app
1. **Chat:** type a question or pick a starter. Click a citation chip to see the source. *Draft this* turns an answer into a complaint draft. Use the **…** menu on a conversation to rename or delete it.
2. **Documents:** drop a PDF (or use *Use sample document*). Open it to read the summary, filter flagged clauses by risk, and tick off next steps.
3. **Drafts:** *New draft* → choose RTI or consumer complaint → fill the details (live preview on the right) → review → generate. In the editor use **Save** (or Ctrl+S), **Copy** and **Download**. You are warned before leaving with unsaved changes.
4. Use the language menu and the moon/sun button at the top to change language and theme. Both are remembered.
5. **Profile:** click your avatar (top right, or your name in the sidebar). There you can change your name, change your password, download your data, or delete your account. Changing the password signs out every other device; this one stays signed in.
6. **Search everywhere:** press **Ctrl + K** to open the command palette.

---

## API overview
Interactive documentation with a "Try it out" button: http://localhost:8000/docs

| Method | Path | What it does |
|---|---|---|
| POST | `/auth/signup` | Create an account, returns a token |
| POST | `/auth/login` | Log in, returns a token |
| GET | `/auth/me` | The logged-in user |
| PATCH | `/auth/me` | Change your name |
| POST | `/auth/change-password` | Change your password (needs the current one). Signs out all other devices and returns a new token. |
| GET | `/auth/me/stats` | Your counts of chats, messages, documents, drafts and cases |
| GET | `/auth/me/export` | Download everything stored about you (JSON) |
| DELETE | `/auth/me` | Permanently delete your account and all your data (needs your password) |
| POST | `/chat/ask` | Ask a question (starts a chat or continues one) |
| GET | `/chats` | List your chats |
| GET / PATCH / DELETE | `/chats/{id}` | Open, rename, delete a chat |
| POST | `/documents/upload` | Upload and analyse a PDF |
| GET | `/documents` | List your documents |
| GET / DELETE | `/documents/{id}` | Open or delete a document |
| POST | `/drafts/generate` | Create a draft from the wizard answers |
| GET | `/drafts` | List your drafts |
| GET / PUT / DELETE | `/drafts/{id}` | Open, edit, delete a draft |
| POST / GET | `/cases` | Start a case from a description of the problem / list your cases |
| GET / DELETE | `/cases/{id}` | Open or delete a case |
| POST | `/cases/{id}/answers` | Answer the follow-up questions |
| POST | `/cases/{id}/evidence` | Upload a photo or PDF as proof (JPEG, PNG, WEBP, PDF; 10 MB; 8 per case) |
| PATCH / DELETE | `/cases/{id}/evidence/{eid}` | Correct what was read from a file / remove it |
| GET | `/cases/{id}/evidence/{eid}/file` | The stored file (owner only) |
| POST | `/cases/{id}/analyze` | Find the law, check the proof, pick the forum |
| GET | `/templates` | The document templates (`?language=en\|hi`) |
| POST | `/cases/{id}/draft` | Create a draft from a template |
| GET | `/cases/{id}/filing-guide` | Step-by-step filing instructions |
| GET | `/lawyers` | Search the lawyer directory (`specialty`, `city`, `min_experience`, `language`, `q`, `limit`, `offset`, `ui=en\|hi`) |
| GET | `/lawyers/options` | Specialties, cities and languages for the search form |
| GET | `/legal-aid` | Free legal help and official helplines (`ui=en\|hi`) |
| GET | `/health` | Server is running |
| GET | `/health/db` | Server can reach the database |

All routes except signup, login and health need the header `Authorization: Bearer <token>`.

---

## Database (Neon)
**Tables** (created automatically on first start): `users`, `chats`, `messages`, `documents`, `drafts`, `cases`, `case_evidence`, and the law data tables `law_acts` and `law_sections` (filled by the loader in `backend/ingest`, see [Law data](#law-data-the-ingest-tool)). Deleting a user, chat or document also deletes what belongs to it; deleting an Act deletes its sections.

**Good to know**
- **Cold starts:** on Neon's free plan the database sleeps after about 5 minutes without use. The first request afterwards can take a few seconds. The backend waits and retries at start-up, and reconnects automatically if Neon closed its connections.
- **Direct vs pooled connection:** the direct connection (no `-pooler` in the host) is recommended. If you ever see "too many connections", use the pooled string from the same dialog instead.
- **SSL** is always required by Neon. The app adds `sslmode=require` for `*.neon.tech` hosts if you forget it.
- **Changing the tables later:** the app only creates tables that are missing. Adding a column to a model later needs a manual `ALTER TABLE` (or a migration tool such as Alembic).
- **Reset all data:** in the Neon SQL Editor run
  `drop table messages, chats, documents, drafts, users cascade;`
  then restart the backend. This does **not** touch the law data tables (`law_acts`, `law_sections`). Also delete `backend/uploads` to remove stored PDFs.
- **Experiment safely:** Neon *branches* are instant copies of your database. Create one before risky changes.

---

## Testing
```
cd backend
venv\Scripts\python.exe -m pip install -r requirements-dev.txt
venv\Scripts\python.exe -m pytest -q
```
About 215 tests cover signup, login, the profile features (name, password change, export, account deletion), rate limiting, chats, documents, drafts, user data isolation, validation, CORS, connection-string handling, database failure behaviour, malformed AI results, server crashes and Hindi drafts, plus the law-data loader (PDF reading and cleaning, section splitting, definitions, validation limits, idempotent loading, embeddings cache, search) and the case engine (facts, proof reading, claim-vs-proof checks, law matching with checked citations, drafts, uploads, rate limits).

By default tests use a temporary local file, so they **never touch your Neon data**.

**To run the tests against Neon (PostgreSQL) itself:** create a separate Neon *branch* called `test` (**Branches → Create branch**), copy that branch's connection string, then:
```
# PowerShell
$env:TEST_DATABASE_URL="<test branch connection string>"
venv\Scripts\python.exe -m pytest -q
```
Never use your `main` branch for this: the tests add test accounts.

The test suite was also run against a real PostgreSQL 16 server with SSL and channel binding enabled (the same connection style Neon uses), together with browser tests of the whole app, including a database that is asleep at start-up, dropped connections and a full outage.

---

## Project status
| Area | Status |
|---|---|
| Sign up, login, logout, protected pages | Done |
| Profile: name, password change, export, account deletion | Done and tested |
| Command palette, history search, print to PDF, offline notice | Done |
| Chat history, rename, delete, retry | Done |
| Document upload and detail pages | Done (analysis uses the AI engine when it is set up, otherwise demo text) |
| Drafts wizard, editor, download as text | Done (simple template, in English or Hindi to match the interface) |
| Neon / PostgreSQL storage, per-user isolation | Done and tested |
| English / Hindi interface, themes, responsive layout | Done |
| **Cases** screens and API (facts, questions, proof reading, law matching, checks, forum, draft, filing steps) | Done and tested end to end in a browser with the demo AI (`LLM_PROVIDER=fake`). With the real AI it needs your Gemini key and has not been run by the developers |
| Changing the proof or answers after an analysis | The old analysis is cleared, so a draft can never be made from results that no longer match |
| Hybrid retrieval, checked citations, "insufficient information" guardrail | Done (keywords always; embeddings when loaded). Needs real law loaded to be meaningful |
| Section-aware loading of the Acts and Rules (`backend/ingest`) | Tool built and tested, including on a realistic Act-style PDF. **The official PDFs still have to be downloaded, loaded and spot-checked by a person** |
| Evaluation benchmark, deployment, user testing | Not started |

---

## Law data: the ingest tool
`backend/ingest/` turns the official PDFs of Acts and Rules into checked, section-by-section rows in the `law_sections` table (one extra row per defined term), with a validation report that compares the result with the official "Arrangement of sections". It runs from the command line. The web app only *reads* the finished tables (and reuses the tool's small `embeddings`, `http` and `textutil` helpers); it never reads PDFs.

```
cd backend
venv\Scripts\python.exe -m pip install -r requirements-ingest.txt
venv\Scripts\python.exe -m ingest.run --status
venv\Scripts\python.exe -m ingest.run --act cpa2019 --dry-run
```
The full guide (where to download each PDF, how to read the reports, how to add an Act, troubleshooting) is in [`backend/ingest/README.md`](backend/ingest/README.md). The PDFs must be downloaded by a person from the official sites (India Code or legislative.gov.in); the tool never downloads anything.

---

## The case engine (Cases screens)
The user describes a problem, uploads proof and gets: the law that applies (with exact citations), a check of the proof against the claim, the right forum, a drafted document and filing steps.

```
problem ──AI──> facts ──code──> follow-up questions ──> answers
photos/PDFs ──AI (vision)──> what is on each file (the person can correct it)
facts ──search of the loaded law (keywords + embeddings)──AI picks──> CODE CHECKS every pick ──> sections
facts + proof ──code only──> supported / contradicted / unverified
category ──YAML files──> forum, time limit, documents offered, filing steps
template + facts ──AI writes only the story and the relief──> the draft
```

**What the AI may not do:** it never decides money limits, deadlines, forums or fees (those are in `backend/app/config_data/*.yaml`, all marked `verified: false` until a person checks them), and it cannot cite law that is not in the database: every pick must be one of the sections it was shown and its quotation must appear in that section's text, otherwise it is dropped. If nothing survives, the analysis **abstains** and no draft is offered.

**The law comes from the ingest tool** ([Law data](#law-data-the-ingest-tool)): load the Acts first (`python -m ingest.run --all --tier 1 --embed`), then set `LLM_PROVIDER=gemini` with your key and the current model names. To try everything with no key and no PDFs, use `LLM_PROVIDER=fake`: facts come from keywords, a file named `bill.jpg` or `label.jpg` is "read" as a bill (price 40) or a label (MRP 30), and a clearly labelled **DEMO placeholder law** is loaded automatically on first start (it is not real law text). It is removed automatically as soon as you load a real Act with the ingest tool, and whenever the server starts with a `LLM_PROVIDER` other than `fake`. In demo mode, name your proof photos `bill.jpg` and `label.jpg` (any image type works): they are then read as a bill (price 40) and a label (MRP 30).

**Where things are:** `app/services/case_engine.py` (the pipeline), `llm.py` (the AI client), `retrieval.py` (search), `verification.py` (claim vs proof), `templates.py` and `app/templates_library/*.yaml` (documents, English and Hindi), `app/config_data/` (categories, forums, filing guides), `app/routers/cases.py` (the API), `backend/ingest/` (loading the law).

**People must do:** check every `forum_rules.yaml` and `filing_guides.yaml` entry against the official sources and set `verified: true` with the date; have the Hindi text and the template wording reviewed by someone fluent (ideally a lawyer); load the real Acts from the official PDFs and spot-check them (see `backend/ingest/README.md`).

---

## Billu the mascot and voice
- **Who he is:** an original character (an orange tabby in an advocate's black coat, white neck bands, gold glasses and a small scales badge). He is drawn in code as an SVG (`frontend/src/components/Mascot.jsx`), so he stays sharp at any size and needs no image files. Moods: `idle`, `wave`, `talking`, `thinking`, `happy`, `oops`. Animations (blinking, tail, ears) stop automatically for people who have asked their device for reduced motion.
- **Where he appears:** the landing page, the empty chat, beside every answer (talking while an answer is read aloud, sorry when there is no source), the "Ask Billu" button, the Cases steps (a short tip under the progress bar) and the lawyers page.
- **His voice:** the words of his answers come from the same citation-checked engine as before (see "The case engine"); the AI is only told to sound warm and simple and never to claim to be a lawyer (`ANSWER_SYSTEM` in `backend/app/services/ai_service.py`). The text around him is in `frontend/src/i18n/*.js` under `mascot`.
- **Change his name:** edit `mascot.name` (and the sentences that use it) in `en.js` and `hi.js`, and the sentence in `ANSWER_SYSTEM`. `npm run check:i18n` makes sure both languages stay in step.
- **Voice input and read-aloud:** `frontend/src/lib/speech.js`. Spoken questions land in the box and the person still presses send. English uses `en-IN` and Hindi `hi-IN`. If the browser has no Hindi voice, it reads Hindi text in its default voice; this depends on the device.

---

## Find a lawyer and free legal help
The page is `/app/lawyers`. It shows, in this order: Billu's advice, **free legal help** (so people who cannot pay see it first), a search form, the results, and tips for choosing a lawyer.

**What it will never do:** invent lawyers, scrape contact details, guess anything about a person, or put a pin on a map where nobody has said an office is.

- **The directory** is the `lawyers` table, filled by **your team** from information people have made public or agreed to share:
  `python -m ingest.lawyers path\to\lawyers.csv` (add `--check` to only check the file; `--template` prints the columns). The loader skips and lists any bad row and loads the rest; loading again updates an entry with the same name and city. Fields, rules and the list of specialties: `backend/ingest/lawyers.py` and `backend/app/config_data/lawyer_options.yaml`.
- **`verified`** is `yes` only after a person has checked the entry (for example against the State Bar Council). Others show "Not yet verified". **Demo entries** (`source` = `demo`) show "Demo listing (fictional)".
- **Maps:** a map appears only for entries with real coordinates (an OpenStreetMap frame, no key needed). `coords_exact = yes` means the office itself; otherwise the page says the pin is only the city centre. Entries without coordinates get an "Open in Google Maps" search link built from their address.
- **Free legal help and helplines** come from `backend/app/config_data/legal_aid.yaml`. **Every entry is `verified: false` until a person checks the number and website on the official source**; the page shows a warning meanwhile. Leave a website or number empty if you are not sure of it.
- **Try it with no data:** with `LLM_PROVIDER=fake`, eight clearly **fictional** demo lawyers are loaded on first start (`python -m ingest.seed_demo --remove` deletes them and the demo law). They are also removed automatically whenever the server starts with a `LLM_PROVIDER` other than `fake`, so made-up lawyers never appear in a real setup.
- **People must do:** build the real directory, verify the helplines, and decide how lawyers consent to be listed (the project does not collect that for you).

---

## Connecting the AI / RAG engine
`backend/app/services/ai_service.py` holds the three hooks used by chat, document upload and the draft wizard. They now use the real engine when `LLM_PROVIDER` is set up and law sections are loaded, and fall back to the demo data otherwise (so the app keeps working before the AI and the law data are set up). The notes below still describe their shapes.

Everything AI-related plugs into **`backend/app/services/ai_service.py`**. It has three functions that currently return demo data. Replace their bodies and keep the return shapes; the rest of the backend and the frontend need no changes.

| Function | Receives | Must return |
|---|---|---|
| `answer_question(question, history)` | the question and earlier messages | `{"answer": str, "citations": [{"act", "section", "title", "excerpt"}]}` |
| `analyze_document(file_path, filename)` | path of the saved PDF | `{"summary": str, "flagged_clauses": [{"clause", "risk_level": "low\|medium\|high", "reason"}], "next_steps": [str]}` |
| `generate_draft(draft_type, details)` | `"rti"`, `"consumer_complaint"` (or the newer types, which use the template library) and the form answers. `details["language"]` is `"en"` or `"hi"`: write the draft in that language | `{"title": str, "content": str}` |

- Return an **empty `citations` list** when support is missing: the interface then shows the "insufficient information" card (your guardrail).
- If any of these functions raises an error, or returns the wrong shape (for example a citation without a `section`, or a missing `answer`), the API answers with a clean `502` and nothing half-saved is stored. A `None` instead of a list is treated as an empty list.
- Text stored in the database may contain any character except the NUL character, which is removed automatically.

---

## Troubleshooting
| Problem | What to do |
|---|---|
| `DATABASE_URL still contains the example placeholder` | You have not pasted your Neon string yet. Edit `backend/.env` (Step 3). |
| `SQLite is not used by this project` | `DATABASE_URL` must be your Neon `postgresql://...` string. |
| `Missing required setting 'DATABASE_URL'` or `SECRET_KEY is missing or too weak` | `backend/.env` is missing or not saved. The key needs 32+ characters. |
| `Could not connect to the database` | Check the password and host in the string, that you are online, and that the project still exists in Neon. Open the Neon console to wake it, then restart the backend. |
| `password authentication failed` | Wrong password in the string. In Neon use **Reset password**, copy the new string. Special characters must be URL-encoded (Neon's copy button already does this). |
| `SSL` or `channel binding` errors | Copy the string again from Neon and keep `?sslmode=require` at the end. |
| `/health/db` shows 503 | The backend cannot reach Neon right now. Wait a few seconds and retry. |
| First request after a pause is slow | Neon was asleep. Normal on the free plan. |
| `running scripts is disabled` for `npm` | Use `npm.cmd` instead of `npm`. |
| "Cannot reach the server" in the website | Terminal 1 is not running. Check http://localhost:8000/health |
| CORS error when signing up | The website address is not in `CORS_ORIGINS` in `backend/.env`. |
| `Too many failed login attempts` | 8 wrong passwords in 10 minutes locks that email for a while. Wait, or restart the backend. |
| Logged out suddenly | Login expired (24 hours) or `SECRET_KEY` changed. Log in again. |
| Port 8000 or 5173 already in use | Close the old terminals or the program using it. |
| `PermissionError: [Errno 13] Permission denied: '...\venv\Scripts\python.exe'` (Windows) | The virtual environment is locked because the backend (`uvicorn --reload`) or a terminal with `(venv)` is still open. Press `Ctrl+C` in every backend terminal and close terminals showing `(venv)`; end any leftover `python.exe` in Task Manager. If the `venv` folder already exists, do not create it again: just run `venv\Scripts\python.exe -m pip install -r requirements.txt`. If it is broken, run `rmdir /s /q venv` and create it again. If it keeps happening, move the project out of OneDrive/Desktop (for example to `C:\Projects\NyayaSaathi`), because OneDrive and antivirus can lock `.exe` files. |
| `The engine "node" is incompatible` or Vite fails to start | Install Node.js 20.19 or newer (22 LTS recommended) from https://nodejs.org |
| "Cannot reach the server" screen after a refresh | The saved login is kept. Start the backend, then press **Try again**. |
| "The AI service is not set up on this server" (Cases, 503) | `LLM_PROVIDER` is `gemini` but `GEMINI_API_KEY` or the model names are empty. For a demo with no key set `LLM_PROVIDER=fake` in `backend/.env`; for the real AI fill in the key and the current model names (see the case engine section). Restart the backend. |
| "Too many AI requests" (429) | You passed `AI_RATE_LIMIT_PER_HOUR` (default 60). Wait, or raise it in `backend/.env` (`0` turns it off). |
| Cases cite "DEMO law (placeholder text, not real law)" | That is the demo AI and demo law (`LLM_PROVIDER=fake`). Load the real Acts with the ingest tool and use the real AI (see the case engine section). |
| The page looks plain or the fonts differ | The fonts come from Google Fonts and need internet. Without it the browser uses its own fonts; everything still works. |

---

## Security notes
- Passwords are stored only as bcrypt hashes. Login does not reveal whether an email exists.
- Login tokens expire after 24 hours and must contain an expiry time.
- Every query is restricted to the logged-in user's own records.
- Failed logins are rate limited per email and address (kept in memory, resets when the backend restarts).
- Only the websites in `CORS_ORIGINS` may call the API from a browser.
- Never share or commit `backend/.env`; it contains your database password and signing key. It is already in `.gitignore`. If it leaks, reset the Neon password and change `SECRET_KEY`.
- The token is kept in the browser's local storage, which is the usual trade-off for this kind of app.

---

## Deployment
**Database:** Neon (already in use).

**Backend on Render** (free web service)
- Root directory `backend`; build command `pip install -r requirements.txt`; start command `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
- Environment variables: `DATABASE_URL`, `SECRET_KEY`, and `CORS_ORIGINS` set to your frontend URL
- Run a single worker. Render's disk is temporary, so uploaded PDFs can disappear after a restart. The free service also sleeps when idle.

**Frontend on Vercel or Netlify**
- Root directory `frontend`; build command `npm run build`; output directory `dist`
- Environment variable `VITE_API_URL` set to the backend URL (set it before building)
- The project includes `vercel.json` and `public/_redirects` so refreshing a page like `/app/chat` works.

---

## Team
Group 335, Department of Computer Engineering & Applications, GLA University, Mathura
Rishi Prakash · Arnav Pandey · Aparna Gautam · Devansh Mishra · Madhav Gupta
Supervisor: Mr. Rick Chatterjee, Assistant Professor
