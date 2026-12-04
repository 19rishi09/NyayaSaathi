# NyayaSaathi Frontend

React 19 (JavaScript) + Vite + Tailwind CSS 4 + React Router 7. Full setup instructions are in the [main README](../README.md).

## Run
Start the backend first, then:
```
copy .env.example .env
npm install
npm run dev
```
Open http://localhost:5173. `.env` holds one value, `VITE_API_URL` (default `http://localhost:8000`).
Mac/Linux: use `cp` instead of `copy`. If PowerShell blocks `npm`, use `npm.cmd`.

## Scripts
| Command | What it does |
|---|---|
| `npm run dev` | development server with live reload |
| `npm run build` | production build into `dist/` |
| `npm run preview` | serve the production build locally |
| `npm run check:i18n` | fails if English and Hindi text do not have the same keys |

## Code map
| Path | Purpose |
|---|---|
| `src/lib/api.js` | the only place that talks to the backend; also pre-loads data so pages open instantly |
| `src/components/AppProvider.jsx` | login state, language, theme, toast messages |
| `src/components/AppShell.jsx` | sidebar layout and the login guard for `/app/*` |
| `src/pages/` | one file per screen |
| `src/i18n/` | English and Hindi text |
| `src/index.css` | all styling (Tailwind is loaded here with the colour theme) |

## Deploying
Set `VITE_API_URL` to the deployed backend before `npm run build`, and add the website address to the backend's `CORS_ORIGINS`. `vercel.json` and `public/_redirects` make page refreshes work on Vercel and Netlify.

## Billu, voice and Find a lawyer
| Path | Purpose |
|---|---|
| `src/components/Mascot.jsx` | Billu the cat, an SVG with moods (`idle`, `wave`, `talking`, `thinking`, `happy`, `oops`) |
| `src/components/BilluBits.jsx` | `BilluAvatar` (his face beside answers), `BilluTip` (a tip bubble), `BilluLauncher` (the floating "Ask Billu" button) |
| `src/lib/speech.js` | voice input and read-aloud with the browser's own speech features (hidden where unsupported) |
| `src/pages/LawyersPage.jsx` | free legal help, directory search, details drawer with an OpenStreetMap frame |
| `e2e/billu_lawyers.py` | Playwright test of the chat with Billu, the launcher and the lawyers page against the real servers |

## Cases (the case engine screens)
Routes: `/app/cases`, `/app/cases/new`, `/app/cases/:caseId` (the step is kept in `?step=1..4`, so a reload restores it).
They talk to the Case API (`src/lib/api.js`, the "cases" block). Run the backend with `LLM_PROVIDER=fake` while developing.

| Path | Purpose |
|---|---|
| `src/pages/CasesPage.jsx`, `NewCasePage.jsx`, `CaseDetailPage.jsx` | list, describe-the-problem, and the four-step case |
| `src/components/case/` | `DescribeStep`, `ProofStep`, `AnalysisStep`, `DraftStep`, shared bits, `useAnnexures` (proof photos for printing) |
| `src/lib/caseUtils.js` | file rules, formatting, pre-fill of template fields |
| `e2e/case_flow.py` | Playwright test of the whole flow, desktop and 390 px (see the file header) |
