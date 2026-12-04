# NyayaSaathi Backend

FastAPI + SQLAlchemy API storing data in **Neon (PostgreSQL)**. Full setup instructions, environment variables, the API table and troubleshooting are in the [main README](../README.md).

## Quick start
```
copy .env.example .env          # then put your Neon DATABASE_URL and a SECRET_KEY in it
python -m venv venv
venv\Scripts\python.exe -m pip install -r requirements.txt
venv\Scripts\python.exe -m uvicorn app.main:app --reload
```
- Interactive API docs: http://localhost:8000/docs
- Database check: http://localhost:8000/health/db
- Tables are created automatically on first start.

## Code map
| File | Purpose |
|---|---|
| `app/main.py` | start-up (database connection with retries), CORS, health routes, database error handling |
| `app/dburl.py` | cleans, validates and normalises the Neon connection string |
| `app/database.py` | engine and connection pool (tuned for Neon) |
| `app/models.py` | tables (users, chats, messages, documents, drafts, cases, case_evidence, law_acts, law_sections); timestamps are always UTC; NUL characters are stripped before saving |
| `app/schemas.py` | what the API accepts and returns; input is validated here |
| `app/routers/` | `auth.py`, `chat.py`, `documents.py`, `drafts.py`, `cases.py` |
| `app/services/ai_service.py` | the three AI hooks (chat, document analysis, draft wizard): real engine when configured, demo data otherwise |
| `app/services/case_engine.py` | the case pipeline: facts, questions, proof reading, law matching (checked by code), analysis, drafts, filing guides |
| `app/services/llm.py`, `fake_llm.py` | the AI client (Gemini over REST, or the deterministic `fake` provider for development and tests) |
| `app/services/retrieval.py` | search of the loaded law: BM25 + embeddings, merged by reciprocal rank fusion |
| `app/services/verification.py` | claim vs proof checks (plain Python, no AI) |
| `app/services/templates.py`, `app/templates_library/` | document templates in English and Hindi |
| `app/config_data/` | categories, forum rules and filing guides (YAML; everything `verified: false` until a person checks it) |
| `ingest/` | **law data loader** (command line): official PDFs -> validated section rows. See `ingest/README.md` |

## Law data
```
venv\Scripts\python.exe -m pip install -r requirements-ingest.txt
venv\Scripts\python.exe -m ingest.run --status
```
Full guide: [`ingest/README.md`](ingest/README.md).

## Tests
```
venv\Scripts\python.exe -m pip install -r requirements-dev.txt
venv\Scripts\python.exe -m pytest -q
```
Uses a temporary local database by default. To test against PostgreSQL set `TEST_DATABASE_URL` to a **separate Neon branch** (see the main README).

## The AI settings and trying the case flow without a key
`LLM_PROVIDER=fake` needs no key and no internet and is what the tests use. For real use: `LLM_PROVIDER=gemini`, `GEMINI_API_KEY`, and the current `LLM_MODEL`, `VISION_MODEL`, `EMBEDDING_MODEL` from Google's documentation; load the real law first with the ingest tool. Full explanation: "The case engine" in the main README.

With `LLM_PROVIDER=fake`, start the server (a clearly labelled DEMO placeholder law is loaded automatically on first start), open http://localhost:8000/docs and call `POST /cases`, `POST /cases/{id}/evidence` (name your files `bill.jpg` and `label.jpg`), `POST /cases/{id}/analyze`, `POST /cases/{id}/draft`, `GET /cases/{id}/filing-guide`. Or just use the website.
