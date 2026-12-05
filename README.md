<div align="center">

# RTI Copilot

**Complaint ignored? Make them answer.**

An AI assistant that turns a citizen's civic complaint into a Right to Information application
asking for the exact records the government must keep. It then reads the reply and drafts the
appeal if the reply falls short.

[![CI](https://github.com/shivaansh0610-LUFFY/RTI-Copilot/actions/workflows/ci.yml/badge.svg)](https://github.com/shivaansh0610-LUFFY/RTI-Copilot/actions/workflows/ci.yml)
[![Live demo](https://img.shields.io/badge/live%20demo-rti--copilot--app01.vercel.app-1e3a8a)](https://rti-copilot-app01.vercel.app)
![React 19](https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![PostgreSQL + pgvector](https://img.shields.io/badge/PostgreSQL-pgvector-4169E1?logo=postgresql&logoColor=white)

[**Live demo**](https://rti-copilot-app01.vercel.app) ·
[Demo script](demo/DEMO.md) ·
[Deployment guide](deploy/README.md) ·
[API docs (local)](http://localhost:8000/docs)

<img src="docs/screenshots/home.jpg" alt="RTI Copilot home page: 'Complaint ignored? Make them answer.'" width="100%">

</div>

---

## Contents

- [The problem](#the-problem)
- [What RTI Copilot does](#what-rti-copilot-does)
- [Screenshots](#screenshots)
- [Built to be trusted](#built-to-be-trusted)
- [Architecture](#architecture)
- [Getting started](#getting-started)
- [Configuration](#configuration)
- [Testing and CI](#testing-and-ci)
- [Deployment](#deployment)
- [Project structure](#project-structure)
- [OJT project track and milestones](#ojt-project-track-and-milestones)
- [Known limitations and roadmap](#known-limitations-and-roadmap)
- [Team](#team)
- [Credits and references](#credits-and-references)

## The problem

The **Right to Information Act, 2005** lets any Indian citizen ask a public authority for its
records. In practice, applications often fail for avoidable reasons:

- **Vague questions get refused.** "Why is the road still broken?" asks for an explanation,
  not a record, and an officer can turn it down (Section 2(f)).
- **Citizens don't know which records exist.** A road repair produces a work order, a
  measurement book, bills and inspection reports. Few people know to ask for them by name.
- **Deadlines slip.** The Public Information Officer (PIO) must reply within 30 days
  (Section 7(1)). The first appeal must then be filed within the next 30 days (Section 19(1)).
- **Replies are hard to read.** A reply can claim an exemption, say "not maintained in the form
  sought", or demand a fee. Each of these needs a different response.

RTI Copilot covers the whole loop for **road grievances against PWD Delhi**: the first
authority it supports.

## What RTI Copilot does

```mermaid
flowchart LR
    subgraph S1["1 · Draft"]
        direction TB
        A["Describe the problem"] --> B["Clarify what is missing"]
        B --> C["Requests, each citing the manual"]
        C --> D["Public info check"]
        D --> E["Officer check"]
        E --> F["Draft in English or Hindi"]
    end
    subgraph S2["2 · Check and file"]
        direction TB
        G["PIO review: score out of 10"] --> H["Apply fix"]
        H --> I(["Citizen files it"])
    end
    subgraph S3["3 · Follow through"]
        direction TB
        J["My RTIs: reply due date"] --> K["Analyse the reply"]
        K --> L["First appeal or follow-up RTI"]
    end
    S1 --> S2 --> S3
```

| Step | What happens |
| --- | --- |
| **Describe** | The citizen writes the problem in plain words. A photo and the device's GPS position can be added; the street name comes from OpenStreetMap. The photo never leaves the device. |
| **Clarify** | The AI asks only what the description leaves out, such as the period or the kinds of record wanted. |
| **Requests** | The grievance becomes specific record requests: work order, inspection report, spending details. Each one can show **"Why ask for this"**: the passage of the CPWD Works Manual or the RTI Act that shows the record must exist, with a link to the PDF page. |
| **Public info** | Checks whether a record is already published, so the citizen doesn't have to file for it. |
| **Officer check** | Reads each request the way a reluctant PIO would. A weak request gets the excuse the officer could use, in red pen, with the section behind it and a better wording. |
| **Draft** | One application in the prescribed format, in **English or हिंदी**, sized for the RTI Online portal's 3,000-character box. Shows the reply due date and the appeal window. Copy it or save it as a PDF. |
| **PIO review** | Scores any application out of 10 on ten fixed checks from the Act and the portal. **Apply fix** repairs each failed check on its own and can be undone. Any application can also be pasted in through *Check a draft*. |
| **My RTIs** | A register of every application, with its filing date, reply deadline, appeal window and the reply's findings. It is saved in the browser, or in an account with the optional **Sign in with Google**. |
| **Analyse the reply** | Upload the PIO's reply (a PDF or `.txt` file; scanned pages are read with OCR in English and Hindi). Each request gets a finding (answered, partly answered, no record, exemption claimed, transferred, fee demanded…) with the line of the reply it rests on, plus a plain-language summary. |
| **First appeal** | Drafts a Section 19(1) appeal for the requests that were not answered, or starts a follow-up RTI. |

RTI Copilot never files on the citizen's behalf and never asks for portal passwords. The
citizen reads the draft and files it themselves.

## Screenshots

All screenshots are of the real app, with answers from the AI and citations from the official
corpus.

<table>
  <tr>
    <td width="50%" valign="top">
      <img src="docs/screenshots/requests.png" alt="Requests step: each request quotes the CPWD Works Manual passage that shows the record must exist">
      <p><b>Requests that cite the rulebook.</b> Each request quotes the manual passage that
      shows the record must exist, with a link to the PDF page.</p>
    </td>
    <td width="50%" valign="top">
      <img src="docs/screenshots/officer-check.png" alt="Officer check: a 'why' question gets the officer's likely refusal in red pen, with a suggested rewording">
      <p><b>Officer check.</b> A "why" question gets the refusal a PIO could give, the section
      behind it, and a rewording that asks for a record instead.</p>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <img src="docs/screenshots/draft-review.png" alt="The drafted application with a PIO-PROOF 10/10 stamp and the PIO review's ten passed checks">
      <p><b>Draft and PIO review.</b> Ten fixed checks, one point each, so "10/10" always means
      the same thing.</p>
    </td>
    <td width="50%" valign="top">
      <img src="docs/screenshots/reply-findings.png" alt="Reply analysis: a plain-language summary and a finding per request, each quoting the line of the reply it rests on">
      <p><b>Reply analysis.</b> A finding per request, each quoting the reply's own words and
      where they appear.</p>
    </td>
  </tr>
  <tr>
    <td colspan="2">
      <img src="docs/screenshots/my-rtis.png" alt="My RTIs: a ruled register with the filing date, registration number and a 'Reply analysed' stamp">
      <p><b>My RTIs.</b> Every application with its deadlines, kept in the browser or in an
      account.</p>
    </td>
  </tr>
</table>

## Built to be trusted

A tool that tells citizens what the law says must not make things up. These rules are enforced
in code, not just in prompts:

- **Citations are retrieved, never written.** A "Why ask for this" passage is always text that
  the search actually found in an official document. If nothing supports a request clearly,
  no citation is shown.
- **Scores come from fixed checks.** The PIO review's score is the number of ten fixed checks
  that pass. The AI's comments sit beside the score and never change it.
- **AI rewrites are verified.** A suggested wording, an improved letter or an *Apply fix* is
  dropped if it adds a number, date or `[blank]` of its own, or if it makes another check fail.
- **"Insufficient evidence" over guessing.** When a reply doesn't clearly answer a request,
  the analysis says so instead of picking a label.
- **Unknowns stay as placeholders.** The appeal leaves the registration number and dates as
  `[placeholders]` for the citizen. The app never guesses them.
- **No AI, no invention.** Without a Groq key, every step falls back to templates and says so.
- **Privacy by default.** Photos stay on the device. Only the street name reaches the server,
  as a `Location:` line in the grievance. Uploaded replies are read and not stored. Sign-in is
  optional, and the server keeps only a hash of the session token. Every account query is
  limited to the signed-in user's own rows, and all inputs are size-limited.

## Architecture

```mermaid
flowchart LR
    U["Browser<br/>React 19 · TypeScript · Vite · Tailwind CSS<br/>(Vercel)"]
    API["FastAPI<br/>drafting · retrieval · checks · reply analysis · appeals · OCR<br/>(Render, Docker)"]
    DB[("PostgreSQL 16 + pgvector<br/>cases · requests · 4,789 passages · accounts<br/>(Neon)")]
    LLM["Groq<br/>openai/gpt-oss-120b"]
    EMB["Embeddings: BAAI/bge-large-en-v1.5<br/>local, or Cloudflare Workers AI"]
    GEO["OpenStreetMap<br/>Nominatim, Photon fallback"]
    PWD["PWD Delhi<br/>live work-report feed"]
    GID["Google Identity<br/>(optional sign-in)"]

    U -->|JSON over HTTPS| API
    U -.-> GID
    API --> DB
    API --> LLM
    API --> EMB
    API --> GEO
    API --> PWD
```

**Retrieval.** The official documents are split into 4,789 passages and embedded with
`BAAI/bge-large-en-v1.5`. A search runs pgvector cosine similarity, to match meaning, together
with PostgreSQL full-text search, to match exact terms such as "Measurement Book". The two
rankings are merged with reciprocal rank fusion (`backend/app/services/retrieval.py`).

**Source corpus.** Eight official documents, downloaded and checksum-verified from
[`backend/data/sources.csv`](backend/data/sources.csv): the RTI Act 2005, the RTI Rules 2012,
the CPWD Works Manuals 2014, 2024 and 2026 with the 2024 SOP and the 2026 Para 4.8
modification, and PWD Delhi's Section 4(1)(b) RTI manual.

| Layer | Technology |
| --- | --- |
| Frontend | React 19, TypeScript, Vite, Tailwind CSS 4, lucide-react, self-hosted fonts via `@fontsource` |
| Backend | FastAPI, Pydantic 2, SQLAlchemy 2, Alembic, psycopg 3 |
| Database | PostgreSQL 16 with pgvector |
| AI | Groq (`openai/gpt-oss-120b`); `BAAI/bge-large-en-v1.5` embeddings via sentence-transformers or Cloudflare Workers AI |
| Documents | PyMuPDF, pypdf, PaddleOCR (English and Devanagari) |
| Location | OpenStreetMap Nominatim and Photon (no API key) |
| Auth | Google Identity Services ID tokens, verified on the API with PyJWT |
| Quality | Vitest + Testing Library, oxlint, pytest, GitHub Actions |
| Hosting | Vercel (web), Render (API), Neon (database): all on free plans |

<details>
<summary><b>API endpoints</b> (interactive docs at <code>/docs</code> when the API is running)</summary>

| Method | Path | Purpose |
| --- | --- | --- |
| `POST` | `/cases` | Create a case from the grievance |
| `POST` | `/cases/{id}/clarify-questions` | Ask only what the description leaves out |
| `POST` | `/cases/{id}/decompose` | Turn the grievance into record requests, with citations |
| `POST` | `/cases/{id}/public-info-check` | Mark requests whose record is already published |
| `POST` | `/cases/{id}/preflight` | Officer check |
| `POST` | `/cases/{id}/draft` | The application, in English or Hindi |
| `POST` | `/cases/{id}/response` | Analyse the PIO's reply |
| `POST` | `/cases/{id}/appeal` | First appeal under Section 19(1) |
| `POST` | `/review-draft` | PIO review of any application |
| `POST` | `/review-draft/fix` | Apply fix for one failed check |
| `POST` | `/extract-text` | Read the text of an uploaded application |
| `POST` | `/geocode` | Street name for a GPS position |
| `POST` | `/auth/google`, `/auth/sign-out` | Optional sign-in |
| `POST` | `/account/rtis/sync` | Keep My RTIs in the account |
| `GET` | `/health` | Health check |

</details>

## Getting started

### Prerequisites

- Node.js 22
- Python 3.12 or newer
- Docker, for PostgreSQL + pgvector (only needed for the backend)
- A free [Groq API key](https://console.groq.com), for real AI output (optional)

### 1. Frontend only (no backend needed)

```bash
npm install
npm run dev          # http://localhost:5173
```

With `VITE_API_URL` unset, the app runs on built-in sample data, which is enough to click
through every page.

### 2. Full stack

Copy `.env.example` to `.env` and set `POSTGRES_PASSWORD` to a password of your own, using
URL-safe characters (for example `openssl rand -hex 24`). When the API runs outside Docker, put
the same password in `DATABASE_URL`. Never commit `.env`.

```bash
# Database (or run the API and database together: docker compose up)
docker compose up db

# Backend
cd backend
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
alembic upgrade head               # create the tables (once)
uvicorn app.main:app --reload      # http://localhost:8000, docs at /docs

# Frontend, in another terminal at the repo root
VITE_API_URL=http://localhost:8000 npm run dev
```

The API only accepts browser requests from `http://localhost:5173` unless `CORS_ORIGINS` says
otherwise. `docker compose up` starts the database but does not create the tables. Run
`alembic upgrade head` once.

### 3. Load the source corpus (for citations)

From `backend/`, with the database running and `DATABASE_URL` set:

```bash
python -m ingest.register_sources --db   # download data/sources.csv, verify checksums
python -m ingest.load_documents          # extract, split, embed and store the passages
```

The first run downloads the embedding model (about 1.3 GB, cached afterwards). Embedding the
~4,800 passages takes about 27 minutes on an Apple-silicon laptop. A rerun skips sources that
are already loaded (`--force` re-ingests them) and finishes in under a second. Then set
`USE_LLM_DRAFTING=true` and `USE_CORPUS_CITATIONS=true`. The API loads the embedding model in the
background at startup, which needs a few GB of memory. Search directly with
`app.services.retrieval.search_passages(query, k)`.

<details>
<summary><b>Notes on photos, location and scanned PDFs</b></summary>

**Photo and location.** "Take a photo" opens the phone's camera (a computer shows a file
picker) and then asks the browser for the device's GPS position. There is no manual pin: only
the device's own GPS fix is used, so the location is never a guess. Browsers only share location
with `https://` pages and `localhost`, so test from a phone over HTTPS, for example through a
tunnel.

**Scanned PDFs.** A page with (almost) no selectable text, such as a scanned manual or a
photocopied reply, is read with PaddleOCR in English and Devanagari. It is a plain pip
dependency. Its model weights download the first time a scanned page is read, so the first OCR
on a new machine needs internet access and takes longer. A scanned page is always much slower
than a text page. If a page is still unreadable, `USE_VISION_OCR` can send it to a
vision-capable Groq model instead (see `.env.example`).

</details>

## Configuration

All settings are environment variables. [`.env.example`](.env.example) documents each one.

| Variable | Default | Purpose |
| --- | --- | --- |
| `POSTGRES_PASSWORD` | none | Database password (required by `docker compose`) |
| `DATABASE_URL` | none | Database URL when the API runs outside Docker |
| `LLM_API_KEY` | none | Groq API key |
| `LLM_MODEL` | `openai/gpt-oss-120b` | Groq model |
| `USE_LLM_DRAFTING` | `false` | Use the AI; when off, every step uses templates and says so |
| `USE_CORPUS_CITATIONS` | `false` | Cite the corpus in each request (needs the corpus and the AI) |
| `USE_PUBLIC_INFO_LOOKUP` | `false` | Real "already public?" lookup (needs the corpus) |
| `CLOUDFLARE_ACCOUNT_ID`, `CLOUDFLARE_API_TOKEN` | none | Embed queries on Cloudflare Workers AI instead of loading the model (for small servers) |
| `GOOGLE_CLIENT_ID`, `VITE_GOOGLE_CLIENT_ID` | none | Enable "Sign in with Google" |
| `CORS_ORIGINS` | `["http://localhost:5173"]` | Browser origins allowed to call the API |
| `OCR_DPI` | `300` | Resolution for reading scanned pages |
| `USE_VISION_OCR`, `VISION_MODEL` | `false` | Fallback for pages OCR cannot read |
| `VITE_API_URL` | none | API address for the frontend; unset means sample data |

## Testing and CI

```bash
npm run lint && npm test && npm run build   # frontend: oxlint, Vitest, type-check and build
cd backend && pytest                        # backend
```

The tests never call Groq and never load the embedding model, so they need no secrets. The
router tests always run on SQLite. The database tests (`test_load_documents.py`,
`test_retrieval.py`, `test_case_store.py`, `test_case_requests.py`, `test_case_persistence.py`)
also run against a real PostgreSQL 16 + pgvector server when `TEST_DATABASE_URL` is set; they
work in a scratch schema and drop it afterwards. Without it, they run on SQLite or are skipped.

[GitHub Actions](.github/workflows/ci.yml) runs both suites on every pull request and every push
to `main`, with a real pgvector database. `main` is protected: changes land through pull
requests with both checks passing.

## Deployment

The app runs on free plans: the website on **Vercel**, the API on **Render** (a Docker image
without PyTorch; search queries are embedded on Cloudflare Workers AI, so it fits in 512 MB), and
the database on **Neon**. A scheduled workflow keeps the free API awake. The step-by-step guide,
including Google sign-in setup, is in [deploy/README.md](deploy/README.md).

To run everything on one server instead (website, API and database, with HTTPS from Caddy), use
[docker-compose.prod.yml](docker-compose.prod.yml); the Vultr guide is in
[deploy/vultr/README.md](deploy/vultr/README.md).

## Project structure

```text
RTI-Copilot/
├── src/                              # React app
│   ├── components/
│   │   ├── home/                     # story home page
│   │   ├── rti-drafting-wizard/      # the 7-step drafting wizard
│   │   ├── pio-review/               # PIO review and Apply fix
│   │   ├── response-analysis-wizard/ # reply analysis, appeal, follow-up RTI
│   │   ├── tracker/                  # My RTIs
│   │   ├── account/                  # Google sign-in
│   │   └── layout/                   # header, footer, the paper look
│   └── account/                      # account sync store
├── backend/
│   ├── app/
│   │   ├── routers/                  # HTTP endpoints
│   │   ├── services/                 # drafting, retrieval, checks, analysis, appeal…
│   │   ├── models/, schemas/         # database tables, API schemas
│   │   └── main.py
│   ├── ingest/                       # corpus download, text extraction, OCR, embedding
│   ├── migrations/                   # Alembic
│   ├── data/                         # sources.csv, live_sources.csv
│   └── tests/
├── demo/                             # 5-minute demo script and a sample PIO reply
├── deploy/                           # free deployment guide
├── docs/screenshots/
├── docker-compose.yml
└── render.yaml
```

## OJT project track and milestones

This repository documents work done in the **On-the-Job Training (OJT)** programme, on the
assigned project track: an AI copilot for drafting and filing RTI requests.

| When | Milestone | Pull requests |
| --- | --- | --- |
| Sep 2026 | Research, requirements and design; drafting and reply-analysis wizards in React | #1–#3 |
| Early Oct 2026 | FastAPI backend, PostgreSQL + pgvector schema, official-document corpus, embeddings, AI drafting | #4–#12 |
| Mid Oct 2026 | Cases stored in PostgreSQL; live sources; photo and GPS location | #13 |
| 11 Nov 2026 | The full RTI loop running end to end with real AI | #14–#15 |
| 17 Nov 2026 | CI on every pull request; officer check and PIO review | #16 |
| 24–25 Nov 2026 | Story home page and paper design; free deployment, live | #17–#22 |
| 27 Nov 2026 | Plain-language summary for any reply; fixes from live testing | #23–#26 |
| 29 Nov 2026 | Google sign-in, Apply fix, PaddleOCR and the Public info step | #27–#29 |

<details>
<summary><b>Month 1 in detail: Week 1 and Week 2</b></summary>

**Week 1: Research and requirement gathering**

- Studied the RTI Act, 2005 and the full online filing process: drafting, fee payment, the
  PIO and appellate authority structure, the 30-day reply timeline and the first appeal.
- Reviewed existing filing portals (`rtionline.gov.in` and state portals) for gaps and
  constraints, such as the 3,000-character limit.
- Defined the problem statement and the target user.
- Gathered functional requirements: drafting help, authority lookup, deadline tracking and
  status updates.
- Set up the repository and the OJT documentation workflow.

**Week 2: Planning and initial development**

- Finalised the high-level design and tech stack: a conversational drafting flow and a backend
  to store and track requests.
- Split the project into core modules: **Application Drafting Assistant**, **Authority
  Lookup** and **Request Tracker**.
- Built the project scaffold and the first drafting workflow.
- Wrote the first RTI application template logic, following the prescribed format and the
  character limit.
- Planned Month 2: fee and payment guidance, the appeal workflow and response tracking.

</details>

## Known limitations and roadmap

**Current limits**

- Only one authority so far: PWD Delhi, for road grievances.
- Scanned replies are read with PaddleOCR, which is slow and needs a lot of memory. On the free
  512 MB server, upload replies as PDFs with selectable text.
- The hosted demo runs with `USE_PUBLIC_INFO_LOOKUP` off, so its Public info step uses the
  offline sample rule instead of a real lookup.
- Groq's free tier limits tokens per minute. Back-to-back runs can hit the limit, and the app
  then falls back to templates.

**Next**

- Deadline reminders by SMS or email.
- More authorities, chosen from the location: MCD, NDMC and DJB.

## Team

Built by [Shivaansh Pandey](https://github.com/shivaansh0610-LUFFY) and
[Prantik](https://github.com/Prantik-07).

## Credits and references

- Home page photos from Wikimedia Commons (CC BY, CC BY-SA, CC0 and GODL-India). Each one is
  credited in the site footer, from `src/components/home/photos.ts`, and a test keeps that list
  complete.
- Fonts: Khand, Kalam, IBM Plex and Noto Serif (SIL Open Font License), bundled with the app,
  so no font service is called.
- Street names: © OpenStreetMap contributors.
- [Right to Information portal](https://rti.gov.in/) ·
  [RTI Online FAQ](https://rtionline.gov.in/faq.php) ·
  [How to file RTI online](https://lawbhoomi.com/how-to-file-rti-online/)

> **Disclaimer.** RTI Copilot is an independent citizen tool. It is not a government website,
> is not run by PWD Delhi, and is not legal advice. Read every draft before you file it.
