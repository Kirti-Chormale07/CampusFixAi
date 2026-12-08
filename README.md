# CampusFix AI

**A self-routing operations platform for campuses and facility teams.**

CampusFix AI takes a report in text, photo or voice (English / हिन्दी / मराठी), triages it,
links duplicates, explains its priority, routes it to the right department with an SLA,
predicts repeat failures and closes the loop with the reporter. A single engine serves both
a campus and an industrial facility through a Campus ⇄ Industry switch.

The application is built for local installation on Windows, with an optional Gemini API
integration. Without an API key it runs a deterministic multilingual rule engine, so intake
and the dashboard remain fully operational offline.

---

## Contents

- [Capabilities](#capabilities)
- [How it works](#how-it-works)
- [Requirements](#requirements)
- [Installation](#installation)
- [Configuration](#configuration)
- [Running the service](#running-the-service)
- [Operating the platform](#operating-the-platform)
- [Sample dataset](#sample-dataset)
- [Project structure](#project-structure)
- [Tests](#tests)
- [Security model](#security-model)
- [Troubleshooting](#troubleshooting)
- [Deployment notes](#deployment-notes)
- [Limitations](#limitations)

---

## Capabilities

| Area | Behaviour |
|---|---|
| **Report intake** | Text, photo or voice. Language-aware sanitising and validation. |
| **Multimodal triage** | Gemini extracts category, building/room, severity, safety flag and a clean title as strict JSON. Rule fallback covers all fields. |
| **Duplicate merging** | Character n-gram similarity + location + 72-hour window clusters reports into one incident with an affected count. |
| **Explainable priority** | Five-factor score with a per-ticket breakdown of points and reasons. |
| **Routing and SLA** | Category-to-department routing, severity-based SLA countdown, automatic one-shot escalation with an AI-drafted message. |
| **Operations dashboard** | Live board, building/floor heatmap, trends, resolution performance, department reliability. |
| **Predictive maintenance** | Repeat-failure windows, weekday spikes and rising-volume alerts, each able to create a preventive ticket. |
| **Weekly report** | Executive brief built from live data: recurring issues, worst block, average fix time, recommended actions. |
| **Anonymous safety queue** | Safety reports skip the public board, are de-identified at intake and require a second passcode to view. |
| **Closing the loop** | Reporter confirms or disputes a fix. A dispute reopens the ticket, restarts the SLA and reduces department reliability. |
| **Grounded assistant** | Natural-language questions answered from live SQLite data: open issues, building hotspots, ticket status, SLA breaches. |
| **Campus / Industry modes** | Separate categories, buildings, departments and criticality profiles on the same schema. |

## How it works

```mermaid
flowchart TD
    A[Report: text / photo / voice] --> B{Triage}
    B -->|Gemini available| C[Gemini JSON triage]
    B -->|API missing or fails| D[Rule-based fallback]
    C --> E[Duplicate check: text + location + 72h]
    D --> E
    E -->|Match| F[Merge into incident<br/>affected count +1]
    E -->|No match| G[Explainable priority score]
    F --> G
    G --> H[Route department + SLA clock]
    H --> I[Live board / heatmap / reliability]
    H --> J[SLA breach → auto-escalate]
    I --> K[Predictive maintenance]
    I --> L[Weekly report]
    H --> M[Reporter confirms fix?]
    M -->|Yes| N[Resolved]
    M -->|No| O[Reopen + SLA restart + reliability down]
    G --> P[Grounded assistant]
```

### Priority formula

```
score = 40 × severity_norm            # severity 1..5
      + 20 × safety_flag              # safety / sensitive report
      + 15 × log(affected + 1)        # reports linked to the incident
      + 15 × min(1, age_hours / 72)   # time unresolved, capped at 72h
      + 10 × location_criticality     # exam hall / lab / utility high; parking low
```

Every ticket exposes a factor table (`Factor | Points | Max | Explanation`) so an
administrator can audit the score.

### Duplicate logic

```
combined = 0.55 × char-trigram cosine(text)
         + 0.30 × location similarity
         + 0.15 × same category
merge when combined ≥ 0.62, the existing ticket is active, and the report is inside
the 72-hour window
```

A very weak text match cannot be rescued by location alone. Anonymous safety reports are
excluded from duplicate matching by design. Different issue families in the same room
(for example a projector fault and an electrical fault) are not merged.

### SLA windows

| Severity | SLA |
|---|---|
| 5 | 2 hours |
| 4 | 4 hours |
| 3 | 8 hours |
| 2 | 24 hours |
| 1 | 48 hours |
| Safety / anonymous | 1 hour |

A scan on every dashboard load escalates breached tickets exactly once and stores the
escalation message. Priority and age are recomputed live.

### Predictive engine

- **Repeat failure:** groups by category + building + room over the last 60 days. Three or
  more reports predict the next failure window from the average interval.
- **Weekday spike:** at least 45% of a group's reports on one weekday (minimum 5 reports)
  raises a preventive alert.
- **Rising volume:** the last 7 days compared with the previous 7 days, flagging
  accelerating categories.

Each alert shows its count, interval and confidence.

## Requirements

- Windows 10/11 (the launchers are written for Windows; the Python app is portable)
- Python 3.10 or newer
- No database server required — SQLite is embedded
- Optional: a Gemini API key for vision, voice, AI-written narratives and free-form chat

## Installation

Run the setup script from the project folder:

```bat
setup.bat
```

The script:

1. Creates a project-local virtual environment in `.venv`.
2. Installs `requirements.txt`.
3. Creates `.env` from `.env.example` and generates strong admin and safety passcodes.
4. Initialises `data/campusfix.db` and loads the sample dataset on first run.

The generated passcodes are printed once during setup. They are not shown inside the
application. Keep them in a password manager.

To rotate credentials later:

```bat
.venv\Scripts\python.exe scripts\init_env.py --force
```

### Manual installation

```bat
py -3 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe scripts\init_env.py
.venv\Scripts\python.exe -c "from campusfix import seed; seed.ensure_seeded()"
```

## Configuration

Configuration is read from `.env` at startup. `.env` is ignored by version control.

| Variable | Default | Purpose |
|---|---|---|
| `GEMINI_API_KEY` | empty | Enables Gemini vision, voice and text triage, AI report narratives and free-form chat |
| `GEMINI_MODEL` | `gemini-3.5-flash` | Gemini model name |
| `ADMIN_PASSCODE` | empty | Admin dashboard credential; the dashboard stays locked when empty |
| `SAFETY_PASSCODE` | empty | Restricted anonymous-safety credential; the queue stays locked when empty |
| `CAMPUSFIX_DB` | `data/campusfix.db` | SQLite database path |
| `AUTO_SEED` | `1` | Load the sample dataset when the database is empty |
| `REPORT_COOLDOWN_SECONDS` | `15` | Per-session anti-spam window |
| `DEDUPE_WINDOW_HOURS` | `72` | Duplicate matching window |
| `DEDUPE_THRESHOLD` | `0.62` | Duplicate similarity threshold |

There are no built-in credentials. If a passcode is unset, the matching view reports a
configuration error instead of allowing access.

## Running the service

```bat
start.bat
```

This starts Streamlit on port 8501 and opens `http://localhost:8501`. Stop the service with
`Ctrl+C` in the terminal window, or close the window.

To choose another port:

```bat
.venv\Scripts\python.exe -m streamlit run app.py --server.port 8502
```

## Operating the platform

| Task | Where |
|---|---|
| Submit a report | **Report an issue** |
| Check a report status and confirm/reopen a fix | **My reports** |
| Review the live board, heatmap, predictions and weekly report | **Admin dashboard** (admin passcode) |
| View anonymous safety reports | **Admin dashboard → Restricted safety** (safety passcode) |
| Ask questions about live data | **Ask the assistant** |
| Rebuild the sample dataset, re-run SLA scan, refresh priorities | **Admin dashboard → Settings** |
| Review architecture, security and assumptions | **About** |

Operational routines:

- Open the dashboard at the start of each shift; the SLA scan runs automatically.
- Review predictive alerts weekly and raise preventive tickets for confirmed patterns.
- Generate the weekly report for management review.
- Back up `data/campusfix.db` before schema changes or bulk resets. SQLite WAL mode means
  `campusfix.db-wal` and `campusfix.db-shm` may also hold recent writes; stop the service
  before copying the files.

## Sample dataset

A fresh installation contains a synthetic dataset shaped around realistic operating
patterns:

- **Lab 2 projector** failed four times in 30 days → recurring-failure prediction.
- **Hostel B water** reports cluster on Mondays → weekday-spike prediction.
- **Library Wi-Fi** incident with 14 affected reports → duplicate clustering.
- **Examination Hall live wire** → critical, safety-flagged, escalated.
- **Anonymous safety queue** with names, phone numbers, email addresses and roll numbers
  redacted at intake.
- 45 days of resolved history → heatmap, trends and reliability scores.
- Industry mode: conveyor jams, a forklift near-miss, a Utility Room gas leak and a missing
  CNC guard.

Rebuild it at any time:

```bat
.venv\Scripts\python.exe scripts\seed_sample.py --reset
```

The dataset is relative to the moment it is generated, so trends and SLA states stay
meaningful.

## Project structure

```
campusfix-ai/
├── app.py                    # Streamlit UI: intake, board, admin, chat, closing loop
├── campusfix/
│   ├── analytics.py          # stats, SLA scan, heatmap, predictions, weekly brief
│   ├── assistant.py          # grounded Q&A over live data
│   ├── config.py             # environment, weights and SLA constants
│   ├── db.py                 # SQLite schema and CRUD
│   ├── dedupe.py             # text + location + time clustering
│   ├── gemini.py             # small REST client (text, JSON, image, audio)
│   ├── priority.py           # explainable score
│   ├── routing.py            # departments, SLA, escalation and closure copy
│   ├── seed.py               # deterministic sample dataset
│   ├── triage.py             # Gemini triage + multilingual rule fallback
│   ├── utils.py              # time, sanitising, language detection, redaction
│   └── verticals.py          # campus / industry categories and criticality
├── scripts/
│   ├── init_env.py           # generate .env with strong credentials
│   └── seed_sample.py        # rebuild the sample dataset
├── tests/                    # priority, dedupe, triage, DB/SLA, seed
├── data/                     # SQLite database (created at setup)
├── .streamlit/config.toml
├── .env.example
├── requirements.txt
├── pyproject.toml
├── setup.bat
└── start.bat
```

## Tests

```bat
.venv\Scripts\pytest -q
```

The suite covers priority ordering and explanations, duplicate match/non-match and time
windows, English/Hindi/Marathi triage, sensitive routing, identifier redaction, input
sanitising, SLA windows, anonymous routing, merge increments, one-shot escalation and sample
dataset integrity.

## Security model

- Passcodes live only in `.env` and are compared in constant time with `hmac.compare_digest`.
- API keys live only in environment variables. `.env` is excluded from version control.
- Anonymous reports store no name, contact or reporter token and are excluded from the public
  board, heatmap and predictions.
- De-identification covers emails, phone numbers, handles, names after *"my name is"*,
  roll/employee IDs and links before storage.
- Inputs are normalised (NFKC), stripped of control characters and length-capped.
- All SQL writes are parameterised.
- SQLite runs with foreign keys and WAL enabled.

## Troubleshooting

| Symptom | Resolution |
|---|---|
| `Admin access is not configured` | Add `ADMIN_PASSCODE` to `.env` and restart the service. |
| `Virtual environment not found` when running `start.bat` | Run `setup.bat` first. |
| Port 8501 already in use | Stop the other process, or start with `--server.port 8502`. |
| Reports are triaged by rules instead of AI | Set `GEMINI_API_KEY` in `.env` and restart. Check the report's AI source label. |
| Dashboard data looks stale | Open **Admin dashboard → Settings** and run *Re-run SLA scan* and *Refresh all priority scores*. |
| Passcodes lost | Run `scripts\init_env.py --force`, then restart the service. |

## Deployment notes

### Streamlit Community Cloud (included)

The repository deploys to Streamlit Community Cloud as-is. On the platform the app
reads its settings from `st.secrets`, which `campusfix/config.py` copies into the
environment, so the same configuration keys work locally and in the cloud.

1. Push the repository to GitHub and sign in at <https://share.streamlit.io> with GitHub.
2. **Create app** → repository `Kirti-Chormale07/CampusFixAi`, branch `main`,
   main file path `app.py`.
3. **Advanced settings** → Python **3.12** or **3.13** → paste the contents of
   `.streamlit/secrets.toml.example` into **Secrets**, filling in
   `ADMIN_PASSCODE` and `SAFETY_PASSCODE` (and optionally `GEMINI_API_KEY`).
4. Deploy. The first boot seeds `data/campusfix.db` with the sample dataset.

Note that the Community Cloud filesystem is ephemeral: reports and resolutions written
at runtime are lost when the app sleeps, reboots or is redeployed (the sample dataset is
re-seeded from `AUTO_SEED`). That is fine for a demo. For durable data, point
`CAMPUSFIX_DB` at Postgres (item 1 below) or run the Docker deployment on a host with a
persistent volume.

### Hardened production deployment

The application is designed for a single-node deployment with local SQLite. For a shared or
public deployment:

1. Move the database to a managed Postgres instance and point `CAMPUSFIX_DB` at it via a
   small adapter (the schema and queries are standard SQL).
2. Inject `ADMIN_PASSCODE`, `SAFETY_PASSCODE`, `GEMINI_API_KEY` and database credentials
   through the hosting platform's secret store, never through committed files.
3. Put the service behind HTTPS and an identity-aware proxy.
4. Schedule the SLA scan and weekly report as background jobs instead of relying on
   dashboard loads.
5. Back up the database and retain event history according to your data-retention policy.

## Limitations

- The sample dataset is synthetic.
- Gemini is optional by design; the rule engine is the guaranteed triage path.
- SLA hours are operational defaults and are configurable in `campusfix/config.py`.
- Duplicate detection uses lexical similarity; embeddings can replace it without changing
  the ticket contract.
- Anonymous redaction is best-effort regex, not a legal anonymity guarantee. Production
  deployments should add human review and a formal privacy workflow.
"# CampusFixAI" 
"# CampusFixAi" 
