# CampusFix AI

CampusFix AI is a platform designed to help colleges, campuses and industrial facilities manage maintenance and safety issues.

Users can report problems through text, photos or voice in English, Hindi and Marathi. The system identifies the issue, checks its priority and sends it to the relevant department. It also checks whether the same problem has already been reported.

The platform has two modes, Campus and Industry. It can run locally on Windows with or without a Gemini API key. Without the key, it uses predefined rules to process reports.

## Features

- **Issue reporting** – Users can report problems using text, photos or voice.
- **Automatic categorization** – The system identifies the type of issue, location and severity.
- **Duplicate detection** – Similar reports are grouped into one incident.
- **Priority scoring** – Each issue receives a score based on its severity, safety risks, location and time pending.
- **Department assignment** – Issues are assigned to the appropriate department automatically.
- **SLA tracking** – Each issue has a deadline for resolution.
- **Dashboard** – Administrators can view pending issues, building heatmaps, trends and department performance.
- **Predictive maintenance** – The system identifies recurring problems that may need preventive maintenance.
- **Anonymous safety reporting** – Sensitive reports are kept in a restricted section.
- **Weekly reports** – Management can review recurring issues, average resolution times and recommended actions.
- **Issue confirmation** – Users can confirm whether a problem has been fixed. If they disagree, the ticket is reopened.
- **AI assistant** – Users can ask questions about current tickets and maintenance data.

## How the system works

1. A user submits an issue.
2. The system checks the report and identifies the category, location and severity.
3. It checks whether a similar issue was reported within the last 72 hours.
4. If a matching issue exists, the new report is linked to it.
5. The system calculates the priority score.
6. The issue is assigned to the relevant department.
7. A resolution deadline is set.
8. The issue appears on the dashboard, unless it is a restricted safety report.
9. If the deadline is missed, the system escalates the issue.
10. Once the department fixes the problem, the reporter can confirm the resolution.
11. If the problem remains, the ticket is reopened.

## Priority calculation

The system considers five factors when deciding how urgent an issue is.

| Factor | Maximum weight |
|---|---:|
| Severity | 40 |
| Safety risk | 20 |
| Number of reports | 15 |
| Time pending | 15 |
| Location importance | 10 |

For example, an exposed electrical wire in a classroom would receive a higher priority than a damaged bench in a parking area.

The dashboard also explains how the score was calculated.

## Duplicate detection

When a new report is submitted, the system compares its text, location and category with existing reports.

A report can be merged if the similarity score reaches 0.62, the existing issue is active and the report falls within the 72-hour window.

Different problems in the same room are kept separate. Anonymous safety reports are also excluded from duplicate matching.

## Resolution deadlines

| Severity | Resolution time |
|---|---|
| Critical (5) | 2 hours |
| High (4) | 4 hours |
| Medium (3) | 8 hours |
| Low (2) | 24 hours |
| Minor (1) | 48 hours |
| Anonymous safety report | 1 hour |

When a deadline is missed, the system records an escalation message. The same ticket is not repeatedly escalated.

## Predictive maintenance

The system looks at previous reports to identify patterns.

- **Recurring issues** – If the same equipment or location has three or more reports within 60 days, the system estimates when the issue may happen again.
- **Weekly patterns** – If at least 45% of a group of reports occur on one weekday, the system flags the pattern. At least five reports are needed.
- **Increasing complaints** – The system compares the last seven days with the previous seven days to identify categories with rising report counts.

For example, if a projector in Lab 2 repeatedly stops working, the system can suggest preventive maintenance.

## Software requirements

- Windows 10 or 11
- Python 3.10 or newer
- SQLite, which is included with Python
- A Gemini API key if AI features are needed

## Installation

### Step 1 — Open the project folder

Download or open the CampusFix AI project folder.

### Step 2 — Run the setup file

```bat
setup.bat
```

The setup file creates a Python environment, installs the required packages, generates passcodes and prepares the database.

Save the generated admin and safety passcodes securely. They are displayed during setup.

### Step 3 — Configure Gemini if needed

Open the `.env` file and add your Gemini API key.

```env
GEMINI_API_KEY=your_api_key
GEMINI_MODEL=gemini-2.5-flash
```

You can leave the API key empty if you want to use the rule-based system.

<<<<<<< HEAD
### Step 4 — Start the application
=======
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
>>>>>>> 41023c16992d43173779a04955d9e6576a690b82

```bat
start.bat
```

The application should open in your browser at:

[http://localhost:8501](http://localhost:8501)

To stop it, press `Ctrl+C` in the terminal.

### Step 5 — Use another port if needed

```bat
.venv\Scripts\python.exe -m streamlit run app.py --server.port 8502
```

## Manual installation

If the setup file does not work, open the terminal in the project folder and run these commands one at a time.

```bat
py -3 -m venv .venv
```

```bat
.venv\Scripts\python.exe -m pip install -r requirements.txt
```

```bat
.venv\Scripts\python.exe scripts\init_env.py
```

```bat
.venv\Scripts\python.exe -c "from campusfix import seed; seed.ensure_seeded()"
```

## Using the application

### Report an issue

1. Open the Report an issue page.
2. Enter a description or provide a photo or voice report.
3. Submit the report.
4. The system checks the issue and assigns its priority.

### Check report status

1. Open My reports.
2. Find your submitted report.
3. Check its current status.
4. Confirm the fix if the issue has been resolved.
5. Reopen it if the problem still exists.

### Access the admin dashboard

1. Open Admin dashboard.
2. Enter the admin passcode.
3. View pending issues and department assignments.
4. Check the heatmap, SLA status and maintenance predictions.
5. Review weekly reports.

### View anonymous safety reports

1. Log in to the admin dashboard.
2. Open Restricted safety.
3. Enter the separate safety passcode.
4. Review the reports.

### Ask the assistant

Open Ask the assistant and enter questions such as:

- Which building has the most pending issues?
- Which tickets have missed their deadlines?
- What problems are repeatedly reported in the hostel?
- How many maintenance issues are currently open?

## Sample data

The project includes sample records for demonstration.

These include:

- A projector in Lab 2 that failed four times in 30 days.
- Water complaints in Hostel B that occur frequently on Mondays.
- A Wi-Fi issue in the library with 14 reports.
- An electrical safety issue in the examination hall.
- Anonymous safety reports with personal details removed.
- 45 days of resolved maintenance tickets.
- Industrial issues such as conveyor jams and equipment faults.

To reset the sample dataset:

```bat
.venv\Scripts\python.exe scripts\seed_sample.py --reset
```

This resets the sample data, so save any records you need beforehand.

## Technologies used

| Technology | Purpose |
|---|---|
| Python | Backend logic |
| Streamlit | User interface and dashboard |
| SQLite | Database |
| Gemini API | Optional AI features |
| HTML and CSS | Interface styling where applicable |
| Batch files | Windows setup and startup |

## Project structure

```text
campusfix-ai/
│
├── app.py
├── campusfix/
│   ├── analytics.py
│   ├── assistant.py
│   ├── config.py
│   ├── db.py
│   ├── dedupe.py
│   ├── gemini.py
│   ├── priority.py
│   ├── routing.py
│   ├── seed.py
│   ├── triage.py
│   ├── utils.py
│   └── verticals.py
│
├── scripts/
│   ├── init_env.py
│   └── seed_sample.py
│
├── tests/
├── data/
├── .streamlit/
├── .env.example
├── requirements.txt
├── pyproject.toml
├── setup.bat
└── start.bat
```

## Security

The application uses separate passcodes for the admin dashboard and anonymous safety reports.

API keys and passcodes are stored in the `.env` file. This file is excluded from version control.

Anonymous reports are processed to remove common personal details, including names, phone numbers, email addresses and identification numbers.

The application also validates input and uses parameterized SQL queries to protect database operations.

Automatic removal of personal information has limitations. A real deployment should include a privacy review process.

## Testing

Run the following command from the project folder.

```bat
.venv\Scripts\pytest -q
```

The tests cover priority scoring, duplicate detection, language processing, anonymous reporting, database operations and SLA escalation.

## Common problems

| Problem | Solution |
|---|---|
| Admin dashboard is locked | Check `ADMIN_PASSCODE` in `.env` and restart. |
| Virtual environment is missing | Run `setup.bat`. |
| Port 8501 is busy | Use port 8502. |
| Gemini is not working | Check the API key and restart the application. |
| Dashboard information is outdated | Open Admin dashboard → Settings and refresh the priorities and SLA scan. |
| Passcode is lost | Generate new passcodes using the command below. |

```bat
.venv\Scripts\python.exe scripts\init_env.py --force
```

<<<<<<< HEAD
## Future improvements
=======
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
>>>>>>> 41023c16992d43173779a04955d9e6576a690b82

For a larger deployment, the project could use PostgreSQL to support more users and concurrent requests. It could also include individual user accounts, background tasks for SLA monitoring and HTTPS for secure access.

The current version is designed for local use with SQLite. The database layer would need to be adapted for PostgreSQL.

## Project objective

The main objective of CampusFix AI is to make maintenance management easier for students, staff and facility teams.

It helps teams track complaints, identify urgent problems, assign work and follow up on repairs. The dashboard also helps administrators understand which buildings have frequent problems and where preventive maintenance may be needed.