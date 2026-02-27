# RivalReview

AI-powered competitor app store review analyser. RivalReview scrapes thousands of reviews from Google Play Store and Apple App Store, then uses a 3-layer AI agent pipeline to extract structured insights — pain points, loves, feature requests, and sentiment trends — across multiple competing apps simultaneously.

---

## What It Does

Product managers and researchers can use RivalReview to:

- Scrape up to 5 competitor apps in a single project
- Analyse reviews across a custom time period (3 months to 2 years)
- Identify the top 20 pain points, loves, and feature requests per app
- Track sentiment trends month by month with combined rating and text analysis
- Compare apps side by side in a structured matrix
- Export a fully formatted 6-sheet Excel report

---

## Tech Stack

| Layer | Technology |
|---|---|
| Backend | FastAPI (Python) |
| Database | SQLite + SQLAlchemy |
| AI | xAI Grok API |
| Scraping | google-play-scraper, app-store-scraper |
| Frontend | Jinja2 Templates + Tailwind CSS |
| Charts | Chart.js |
| Export | openpyxl |

---

## Agent Architecture

RivalReview uses a 3-layer AI analysis pipeline. Each layer builds on the previous one, progressively synthesising raw reviews into actionable PM insights.

### Layer 1 — Monthly Batch Agent (`agents/monthly_batch_agent.py`)

Analyses reviews month by month. Each month is sent to Grok as a separate API call, keeping context sizes manageable even for apps with tens of thousands of reviews.

**Input:** Sampled reviews from the database (balanced by month or newest first)  
**Output:** Per-month JSON blobs containing pain points, loves, feature requests, and sentiment percentages

**Sampling strategies:**
- **Balanced by Month** — takes an equal number of reviews from each month, ensuring every period is represented evenly. Best for trend analysis.
- **Newest First** — takes the most recent reviews up to the selected count. Best for understanding the current state of an app.

**Quality scoring:** Each Grok response is scored 0–1. Responses scoring below 0.7 are automatically retried once.

### Layer 2 — App Synthesis Agent (`agents/app_synthesis_agent.py`)

Unifies all monthly results for a single app into canonical top-20 lists. Merges near-duplicate themes (e.g. "app crashes" + "frequent crashes" → "App Crashes"), re-ranks by total volume across all months, and generates an actionable per-app PM summary.

**Input:** All monthly batch results for one app  
**Output:** Unified top-20 pain points, loves, and feature requests with review excerpts, plus a 5–8 sentence PM summary

**Quality scoring:** Checks theme specificity, summary length, and excerpt presence. Retries once if below 0.7. Times out gracefully with up to 3 retries on API failures.

### Layer 3 — Cross-App Synthesis Agent (`agents/cross_app_agent.py`)

Combines all app-level results into a final cross-app PM report. Calculates combined sentiment trend data and identifies shared patterns and differentiators across all apps in the project.

**Input:** App synthesis results for all apps in the project  
**Output:** Combined sentiment trend (per app, per month), cross-app PM summary, shared pain points, per-app differentiators, and common feature gaps

**Sentiment trend calculation:**
- Rating-based sentiment (60% weight) — calculated from star ratings across all scraped reviews
- Text-based sentiment (40% weight) — extracted by Grok from review text in Layer 1
- Combined = (rating sentiment × 0.6) + (Grok sentiment × 0.4)

---

## Progress Pipeline

| Phase | Agent | Progress |
|---|---|---|
| Scraping | scraping_agent.py | 0% → 30% |
| Monthly Batch Analysis | monthly_batch_agent.py | 30% → 70% |
| App Synthesis | app_synthesis_agent.py | 70% → 85% |
| Cross-App Synthesis | cross_app_agent.py | 85% → 98% |
| Complete | — | 100% |

---

## Project Structure

```
RivalReview/
├── main.py                        # FastAPI app entry point
├── models.py                      # SQLAlchemy database models
├── database.py                    # Database connection setup
├── init_db.py                     # Database initialisation script
├── ARCHITECTURE.md                # Detailed agent architecture and eval guide
│
├── agents/
│   ├── scraping_agent.py          # Play Store + App Store scraper
│   ├── monthly_batch_agent.py     # Layer 1 — monthly review analysis
│   ├── app_synthesis_agent.py     # Layer 2 — per-app theme unification
│   └── cross_app_agent.py         # Layer 3 — cross-app synthesis
│
├── services/
│   ├── grok.py                    # Grok API client (sync, with retry)
│   └── excel_export.py            # Excel report generator
│
├── routers/
│   ├── projects.py                # Project CRUD + analysis pipeline
│   ├── scrape.py                  # App metadata fetch endpoint
│   └── settings.py                # API key management
│
└── templates/
    ├── base.html                  # Base layout with nav
    ├── home.html                  # Landing page
    ├── dashboard.html             # Main dashboard (new research + projects)
    ├── confirm.html               # Volume confirmation screen
    └── results.html               # Results screen with charts and tables
```

---

## Database Schema

```
Project
  ├── id, name, store, period_start, period_end
  ├── status: scraping | awaiting_confirmation | analysing | completed | failed | cancelled
  ├── progress_percent, current_status_label, error_message
  └── apps[]

App
  ├── id, project_id, app_id, name, thumbnail_url, store_url
  ├── review_count, selected_count, sampling_strategy
  └── reviews[], app_analysis

Review
  ├── id, app_id, text (nullable), rating, date, device_type, brand

AppAnalysis  (Layer 1 + 2 output)
  ├── monthly_batches        — Layer 1 per-month JSON
  ├── pain_points            — Layer 2 unified top 20
  ├── loves                  — Layer 2 unified top 20
  ├── feature_requests       — Layer 2 unified top 20
  ├── top_review_excerpts    — best quotes per theme
  ├── summary_text           — per-app PM narrative
  └── quality_score

Analysis  (Layer 3 output)
  ├── project_id
  ├── sentiment_trend        — combined sentiment per app per month
  └── combined_summary       — cross-app PM narrative
```

---

## Excel Export

The exported `.xlsx` file contains 6 sheets:

| Sheet | Contents |
|---|---|
| Summary | Project metadata and cross-app PM summary |
| Sentiment Trend | Monthly positive and negative % per app |
| Pain Points | Top 20 pain points per app, side by side |
| Loves | Top 20 loves per app, side by side |
| Feature Requests | Top 20 feature requests per app, side by side |
| App Summaries | Per-app PM narrative summaries |

---

## Setup

**Requirements:** Python 3.10+, xAI API key

```bash
# Clone the repository
git clone https://github.com/yourusername/rivalreview.git
cd rivalreview

# Create and activate virtual environment
python -m venv .venv
.venv\Scripts\activate        # Windows
source .venv/bin/activate     # Mac/Linux

# Install dependencies
pip install fastapi uvicorn sqlalchemy google-play-scraper app-store-scraper httpx openpyxl jinja2 python-multipart python-dotenv

# Set up environment variables
cp .env.example .env
# Add your GROK_API_KEY and GROK_MODEL to .env

# Initialise database
python init_db.py

# Start the server
uvicorn main:app --reload
```

Open `http://localhost:8000` in your browser.

---

## API Key

RivalReview supports two ways to provide your xAI API key:

1. **`.env` file** — for local development: set `GROK_API_KEY=your_key`
2. **Settings UI** — click the ⚙ Settings button in the top nav to save your key to the database