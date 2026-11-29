# RTI Copilot

[![CI](https://github.com/shivaansh0610-LUFFY/RTI-Copilot/actions/workflows/ci.yml/badge.svg)](https://github.com/shivaansh0610-LUFFY/RTI-Copilot/actions/workflows/ci.yml)

RTI Copilot is an AI-powered assistant that helps Indian citizens exercise their
**Right to Information (RTI) Act, 2005** rights. It guides a user through
identifying the correct public authority, drafting a legally sound RTI
application, and tracking the request through to a response — lowering the
barrier for citizens who find the current filing process (via
[rtionline.gov.in](https://rtionline.gov.in) or state portals) confusing or
time-consuming.

## Why this project

The RTI Act empowers any Indian citizen to request information from central
and state government bodies. In practice, applicants struggle with:

- Identifying the correct **Public Information Officer (PIO)** / department
  for their query.
- Writing a request that is specific enough to get a useful answer, within
  the 3,000-character limit enforced on the online portal.
- Tracking statutory deadlines (a PIO must respond within 30 days, after
  which a first appeal can be filed).
- Understanding fees and payment steps (typically ₹10 via net banking).

RTI Copilot aims to remove this friction with an AI assistant that drafts
applications, explains the process in plain language, and keeps the
applicant informed of next steps and deadlines.

## Project Track & OJT Agenda

This repository documents the work completed under the **On-the-Job
Training (OJT)** program, aligned to the assigned Project Track: building an
AI copilot for RTI request drafting and filing assistance.

## Milestone: Month 1 (Week 1 & Week 2)

### Week 1 — Research & Requirement Gathering

- Studied the RTI Act, 2005 and the end-to-end online filing process
  (application drafting, fee payment, PIO/appellate authority structure,
  30-day response timeline, first appeal process).
- Reviewed existing RTI filing portals (`rtionline.gov.in` and state-level
  portals) to understand current UX gaps and constraints (e.g. the
  3,000-character application limit).
- Defined the problem statement and target user persona for RTI Copilot.
- Gathered functional requirements: application drafting assistance,
  authority/department lookup, deadline tracking, and status updates.
- Set up the project repository and OJT documentation workflow.

### Week 2 — Planning & Initial Development

- Finalized the high-level system design and chosen tech stack for the
  copilot (conversational drafting flow + backend for storing/tracking
  requests).
- Broke down the project into core modules: **Application Drafting
  Assistant**, **Authority Lookup**, and **Request Tracker**.
- Began implementation of the initial project scaffold and core drafting
  workflow.
- Drafted the first version of the RTI application template logic, based on
  the prescribed RTI request format and character limits.
- Identified follow-up items for Month 2: fee/payment guidance, appeal
  workflow, and response tracking.

## What it does now

The whole RTI loop runs end to end, for road grievances against PWD Delhi:

1. **Describe** the problem, optionally with a photo and a pin on the map.
2. **Clarify**: the AI asks only what the description leaves out.
3. **Requests**: the grievance becomes specific record requests. Each one can cite the
   passage of the CPWD Works Manual or the RTI Act that shows the record should exist
   (retrieval over the official corpus; a citation is only ever a passage that was found).
4. **Draft**: one application for the portal's text box, in English or Hindi, with the
   reply deadline and the first-appeal window.
5. **Analyse the reply**: upload the PIO's reply (PDF with text, or .txt). Each request gets
   a finding (answered, partly answered, no record, exemption, transfer, fee demanded...)
   with the line of the reply it rests on, or "insufficient evidence" when it is unclear.
6. **First appeal**: a Section 19(1) appeal drafted from those findings.

Around it: a home page that tells the story in chapters (a slideshow of road problems and
the record that answers each, the five records Section 2(j) lets you ask for, a 30-second demo
that plays on the application sheet, and polaroids of the problems PWD handles; the first step
of the draft offers those problems as opening words), **My RTIs**
(every draft, with the reply due date and the appeal window once the filing date is entered, and
the findings of each analysed reply), an optional **Sign in with Google** that keeps My RTIs in an
account on any device (without it, the list stays in the browser), and print / save as PDF for the draft and the appeal. Inputs are
size-limited on the API.

The pages after the home page share its look (paper, ink blue, Khand titles; the colours and
fonts are Tailwind theme values in `src/index.css`), each with one touch from paper
(`src/components/layout/paper.css`): the application on a taped sheet with the PIO review's
score stamped on it, the officer check's excuses in red pen in the margin, the PIO review's
score as a rubber stamp, the PIO's reply marked with highlighters (green answered, amber partly,
red refused), and My RTIs as a ruled register with the deadlines as date stamps.

The home page's photos come from Wikimedia Commons under CC BY, CC BY-SA, CC0 and GODL-India;
each is credited in the page footer, from `src/components/home/photos.ts`, which a test keeps
complete. Its fonts (Khand, Kalam, IBM Plex, Noto Serif; SIL Open Font License) are bundled
with the app through `@fontsource`, so no font service is called.

The AI runs on Groq (`USE_LLM_DRAFTING`); without it every step falls back to templates and
says so, never to invented content. `demo/DEMO.md` is a five-minute demo script, and
`demo/sample-pio-reply.pdf` a made-up reply to try the analysis with.

### Apply fix

Each check the PIO review fails can be fixed on its own (`app/services/pio_fix.py`): a line the Act
supplies goes in at once, the period and the place need one detail from the citizen, and anything
else is reworded by the AI and shown before it is applied. A fix is kept only if its check now
passes, no other check fails because of it, and it adds no number, date or blank of its own. The
new score shows at once, and the fix can be undone.

### Accounts

Signing in is optional. The browser gets an ID token from Google's button (whose script is loaded
only when someone asks to sign in); the API checks its signature against Google's public keys, that
it was made for this site, and that it has not expired, then gives the browser a random session
token and stores only its hash (`app/services/google_identity.py`, `app/account_store.py`). Every
account query is limited to the signed-in user's own rows. Each change is kept in the browser and
sent a moment later, so a sleeping server loses nothing; the later change wins between devices
(`src/account/store.ts`). Signing out removes the list from that browser. Photos, uploaded files,
the name and address for the printed letter, and half-written applications are not saved.

Next: deadline reminders by SMS or email, and other authorities (MCD, NDMC, DJB).

## Running locally

Copy `.env.example` to `.env` first and set `POSTGRES_PASSWORD` to a password
of your own, using URL-safe characters (e.g. `openssl rand -hex 24`). When
running the API outside Docker, put the same password in `DATABASE_URL`.
Never commit `.env`.

**Frontend** (React + Vite):

```
npm install
npm run dev
```

With `VITE_API_URL` unset the UI runs on built-in mock data and needs no
backend. `npm test` runs the frontend tests (Vitest), `npm run lint` the linter.

*Photo and location* (Describe step): "Take a photo" opens the phone's camera
(a computer shows a file picker) and then asks the browser for the device's
GPS position; the browser shows its own permission prompt. There is no manual
pin to place -- only the device's own GPS fix is ever used, so the location
can never be a guess the citizen made rather than one the device confirmed.
The street name comes from the backend's `/geocode`, and the result reaches
the backend only as a `Location:` line in the grievance text. **The photo
itself never leaves the browser.** No API key is needed. Browsers only give a
location to `https://` pages (and `localhost`), so test from a phone over
https, for example through a tunnel.

**Backend** (FastAPI, in `backend/`):

```
cd backend
python -m venv .venv
.venv\Scripts\activate          # macOS/Linux: source .venv/bin/activate
pip install -r requirements-dev.txt
uvicorn app.main:app --reload   # http://localhost:8000, docs at /docs
pytest
```

Or run the API together with PostgreSQL + pgvector: `docker compose up`.

Cases and their information requests are stored in PostgreSQL, so creating a
case needs the database, `DATABASE_URL`, and the tables: run
`alembic upgrade head` (from `backend/`, with `DATABASE_URL` set, as in the
next section) once. `docker compose up` starts the database but does not create
the tables. Cases survive a restart of the API.

**Source corpus** (the official documents the copilot searches, also in
`backend/`, with the database running and `DATABASE_URL` set):

```
alembic upgrade head                       # create the tables
python -m ingest.register_sources --db     # download data/sources.csv, verify checksums, fill `sources`
python -m ingest.load_documents            # extract, split, embed and store the passages
```

With the corpus loaded, `USE_CORPUS_CITATIONS=true` (and `USE_LLM_DRAFTING=true`) makes the
generated requests cite it. The API then loads the embedding model at startup, in the
background, which needs a few GB of memory.

`load_documents` is safe to rerun (sources that already have a document are
skipped; `--force` re-ingests them). The first run downloads the embedding
model, BAAI/bge-large-en-v1.5 (about 1.3 GB, cached afterwards), and embedding
the ~4,800 passages is slow on a laptop (about 27 minutes on an Apple-silicon
Mac); a rerun that has nothing to do takes under a second. Search them with
`app.services.retrieval.search_passages(query, k)`.

A page with (almost) no selectable text -- a scanned manual, a photocopied PIO
reply uploaded for response analysis -- is read with OCR (PaddleOCR) instead
of being skipped. It is a plain pip dependency, no separate binary install
needed; its English and Devanagari (Hindi) model weights download once, the
first time a scanned page is OCR'd, and are cached afterwards, so the first
OCR on a fresh machine or a freshly deployed server needs outbound internet
and takes noticeably longer than later ones. A scanned page takes noticeably
longer than a text page to ingest or analyse either way. If a page is still
unreadable after that (`USE_VISION_OCR`), it is re-read by a vision-capable
Groq model instead -- see `.env.example`.

The tests never load that model. A few of them (`test_load_documents.py`,
`test_retrieval.py`, `test_case_store.py`, `test_case_requests.py`,
`test_case_persistence.py`) also run against a real database when
`TEST_DATABASE_URL` points at a PostgreSQL 16 + pgvector server; they work in a
scratch schema and drop it afterwards. Without it they run on SQLite or skip;
the router tests always run on SQLite and need no database.

## Deploying

The app can run for free: the website on Vercel, the API on Render (with its search queries
embedded on Cloudflare Workers AI, so it fits in 512 MB) and the database on Neon. The steps,
and how the tests guard every deploy, are in [deploy/README.md](deploy/README.md).

## References

- [Right to Information portal](https://rti.gov.in/)
- [RTI Online — Frequently Asked Questions](https://rtionline.gov.in/faq.php)
- [How to File RTI Online: A Comprehensive Guide](https://lawbhoomi.com/how-to-file-rti-online/)
