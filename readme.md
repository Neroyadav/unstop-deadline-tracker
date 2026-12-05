# Case Competition Intelligence & Deadline Automation System

An end-to-end, serverless Python workflow automation system built to track multi-round case competition deadlines and surface newly listed management challenges from Unstop via daily Telegram alerts.

---

## Business Problem & Motivation
Participating in multiple national B-school case competitions simultaneously creates two recurring bottlenecks:
1. **Hidden Round Timelines:** Competition dashboards typically highlight registration closing dates rather than individual quiz, deck submission, or presentation round deadlines.
2. **Manual Discovery & Pagination Limits:** Web dashboards truncate registrations to Page 1 and require daily manual filtering to spot newly posted management, consulting, and strategy competitions.

---

## Solution Architecture & Key Features
- **Automated Session & API Extraction:** Uses **Playwright** with persistent session state (`auth.json`) to query Unstop's private REST APIs and extract nested round-by-round schedules across active competitions.
- **Full Multi-Page Pagination & Deduplication:** Automatically loops through all pages of `live` and historical registrations so no competition beyond Page 1 is missed and previously joined events are excluded.
- **72-Hour Prioritized Deadline Alerts:** Evaluates upcoming round timestamps in IST and pushes urgency-ranked reminders (`🔥` <24h, `⏳` <72h) directly to Telegram.
- **48-Hour Opportunity Discovery Engine:** Scans newly listed open competitions within a rolling 48-hour window using domain-specific management keywords (`strategy`, `consulting`, `marketing`, `finance`, `product`, `operations`, `analytics`).
- **Zero-Cost Cloud Execution:** Scheduled daily at **08:12 AM IST** (`cron: "42 2 * * *"`) on **GitHub Actions** with encrypted credential management via GitHub Secrets.

---

## Tech Stack
- **Language & Automation:** Python 3.12, Playwright
- **APIs & Data Parsing:** Unstop REST APIs, JSON, Telegram Bot API
- **CI/CD & Scheduling:** GitHub Actions, GitHub Secrets

---

## Repository Structure
```text
├── .github/workflows/
│   └── daily_alert.yml   # Scheduled GitHub Actions workflow (08:12 AM IST)
├── main.py               # Core pagination, round-extraction, filtering & Telegram alert script
└── README.md             # Project overview and architecture documentation
```

---

## Additional Analytics & Strategy Portfolio
- **[Interactive Indian Stocks Analysis Dashboard](https://share.gemini.google/If3ur8Jauo8P):** Multi-sector equity screening and financial performance visualization tool.

---

**Author:** [Ankit Kumar](https://www.linkedin.com/in/ankit-kumar-51733b2b2) | MBA Candidate (2026–28), DoMS, NIT Tiruchirappalli
