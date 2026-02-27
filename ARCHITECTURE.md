# RivalReview — Agent Architecture

## Overview

RivalReview uses a 3-layer AI analysis pipeline. Each layer builds on the previous one, progressively synthesising raw reviews into actionable PM insights.

```
┌─────────────────────────────────────────────────────────────────────────┐
│                         USER INTERFACE                                  │
│  Dashboard → New Research Form → Volume Confirmation → Results Screen   │
└─────────────────────────┬───────────────────────────────────────────────┘
                          │
                          ▼
┌─────────────────────────────────────────────────────────────────────────┐
│                      SCRAPING PIPELINE                                  │
│                   agents/scraping_agent.py                              │
│                                                                         │
│  Input:  App Store URLs + date range                                    │
│  Output: Raw reviews saved to DB (text, rating, date, device)           │
│                                                                         │
│  ├── Play Store  → google-play-scraper (200/batch, pagination)          │
│  └── App Store   → app-store-scraper (1000 batch, manual filter)        │
│                                                                         │
│  Progress: 0% → 30%                                                     │
└─────────────────────────┬───────────────────────────────────────────────┘
                          │
                          ▼ (user confirms volume + sampling strategy)
┌─────────────────────────────────────────────────────────────────────────┐
│                       LAYER 1 — MONTHLY BATCH AGENT                     │
│                   agents/monthly_batch_agent.py                         │
│                                                                         │
│  Purpose:                                                               │
│    Analyse reviews month by month to extract structured themes          │
│    and track how sentiment changes over time.                           │
│                                                                         │
│  Input:  Sampled reviews from DB (balanced or newest-first)             │
│  Output: Monthly JSON blobs saved to AppAnalysis.monthly_batches        │
│                                                                         │
│  Per-month Grok prompt extracts:                                        │
│    ├── pain_points   → specific problems + volume + excerpts            │
│    ├── loves         → specific praises + volume + excerpts             │
│    ├── feature_requests → specific asks + volume + excerpts             │
│    └── sentiment     → positive_percent + negative_percent              │
│                                                                         │
│  Sampling strategies:                                                   │
│    ├── balanced  → equal reviews per month (best for trend analysis)    │
│    └── newest    → most recent reviews first (best for current state)   │
│                                                                         │
│  Rate limiting: 0.5s delay between Grok calls                          │
│  Context limit: 500 reviews per month max sent to Grok                 │
│                                                                         │
│  Quality Metrics (target score ≥ 0.7):                                 │
│    ├── At least one of pain_points or loves must be non-empty  (-0.4)  │
│    ├── Sentiment must be present                               (-0.3)  │
│    └── Top items must include excerpts                         (-0.1)  │
│                                                                         │
│  On quality < 0.7: one automatic retry                                  │
│  Progress: 30% → 70%                                                    │
└─────────────────────────┬───────────────────────────────────────────────┘
                          │
                          ▼
┌─────────────────────────────────────────────────────────────────────────┐
│                       LAYER 2 — APP SYNTHESIS AGENT                     │
│                   agents/app_synthesis_agent.py                         │
│                                                                         │
│  Purpose:                                                               │
│    Unify monthly themes into canonical top-20 lists per app.            │
│    Merge near-duplicate themes, re-rank by total volume,                │
│    and generate an actionable per-app PM summary.                       │
│                                                                         │
│  Input:  AppAnalysis.monthly_batches (all months for one app)           │
│  Output: Saves to AppAnalysis:                                          │
│    ├── pain_points         → top 20 unified themes + volume + excerpts  │
│    ├── loves               → top 20 unified themes + volume + excerpts  │
│    ├── feature_requests    → top 20 unified themes + volume + excerpts  │
│    ├── top_review_excerpts → best quotes for top 5 themes               │
│    ├── summary_text        → actionable PM summary (5-8 sentences)      │
│    └── quality_score       → float 0-1                                  │
│                                                                         │
│  Theme unification example:                                             │
│    "app crashes" + "frequent crashes" + "crashing" → "App Crashes"     │
│                                                                         │
│  Quality Metrics (target score ≥ 0.7):                                 │
│    ├── At least one of pain_points or loves non-empty          (-0.4)  │
│    ├── summary_text must be ≥ 100 characters                   (-0.3)  │
│    ├── Top items must include excerpts                         (-0.1)  │
│    └── Themes must be specific (≥ 2 words each)               (-0.2)  │
│                                                                         │
│  On quality < 0.7: one automatic retry                                  │
│  On timeout: up to 3 retries with 5s delay between attempts            │
│  Progress: 70% → 85%                                                    │
└─────────────────────────┬───────────────────────────────────────────────┘
                          │
                          ▼
┌─────────────────────────────────────────────────────────────────────────┐
│                     LAYER 3 — CROSS-APP SYNTHESIS AGENT                 │
│                   agents/cross_app_agent.py                             │
│                                                                         │
│  Purpose:                                                               │
│    Combine all app-level results into a final cross-app PM report.      │
│    Calculate combined sentiment trend and identify shared patterns      │
│    and differentiators across all analysed apps.                        │
│                                                                         │
│  Input:  AppAnalysis records for all apps in project                    │
│  Output: Saves to Analysis:                                             │
│    ├── sentiment_trend   → per-app monthly sentiment JSON               │
│    └── combined_summary  → cross-app PM summary (8-12 sentences)        │
│                                                                         │
│  Sentiment trend calculation (per app, per month):                      │
│    ├── Rating-based sentiment  (weight: 60%)                            │
│    │     positive = reviews with 4-5★ / total reviews that month       │
│    │     negative = reviews with 1-2★ / total reviews that month       │
│    ├── Grok text-based sentiment  (weight: 40%)                         │
│    │     positive_percent from monthly_batches                          │
│    │     negative_percent from monthly_batches                          │
│    └── Combined = (rating × 0.6) + (grok × 0.4)                        │
│                                                                         │
│  Cross-app Grok prompt extracts:                                        │
│    ├── combined_summary      → holistic PM narrative                    │
│    ├── shared_pain_points    → issues appearing in 2+ apps              │
│    ├── differentiators       → what each app does uniquely well         │
│    └── common_feature_gaps   → features requested across multiple apps  │
│                                                                         │
│  Quality Metrics (target score ≥ 0.7):                                 │
│    ├── combined_summary must be ≥ 200 characters               (-0.4)  │
│    ├── shared_pain_points must exist                           (-0.2)  │
│    ├── differentiators must exist                              (-0.2)  │
│    └── common_feature_gaps must exist                          (-0.1)  │
│                                                                         │
│  On quality < 0.7: one automatic retry                                  │
│  On timeout: up to 3 retries with 5s delay between attempts            │
│  Progress: 85% → 98% → 100%                                             │
└─────────────────────────┬───────────────────────────────────────────────┘
                          │
                          ▼
┌─────────────────────────────────────────────────────────────────────────┐
│                         RESULTS + EXPORT                                │
│                                                                         │
│  Results Screen  → sentiment chart, matrix tables, PM summaries         │
│  Excel Export    → 6-sheet formatted .xlsx report                       │
│    ├── Sheet 1 — Summary          (project info + combined summary)     │
│    ├── Sheet 2 — Sentiment Trend  (monthly % per app)                   │
│    ├── Sheet 3 — Pain Points      (top 20 per app, side by side)        │
│    ├── Sheet 4 — Loves            (top 20 per app, side by side)        │
│    ├── Sheet 5 — Feature Requests (top 20 per app, side by side)        │
│    └── Sheet 6 — App Summaries    (per-app PM narrative)                │
└─────────────────────────────────────────────────────────────────────────┘
```

---

## Progress Bar Breakdown

| Phase | Agent | Progress Range |
|---|---|---|
| Scraping | scraping_agent.py | 0% → 30% |
| Monthly Batch Analysis | monthly_batch_agent.py | 30% → 70% |
| App Synthesis | app_synthesis_agent.py | 70% → 85% |
| Cross-App Synthesis | cross_app_agent.py | 85% → 98% |
| Complete | — | 100% |

---

## Database Schema

```
Project
  ├── id, name, store, period_start, period_end
  ├── status: scraping | awaiting_confirmation | analysing | completed | failed | cancelled
  ├── progress_percent: 0-100
  ├── current_status_label: human readable label
  └── apps[] → App

App
  ├── id, project_id, app_id, name, thumbnail_url, store_url
  ├── review_count: total scraped
  ├── selected_count: user-confirmed for analysis
  ├── sampling_strategy: balanced | newest
  ├── reviews[] → Review
  └── app_analysis → AppAnalysis

Review
  ├── id, app_id
  ├── text: nullable (empty reviews kept for rating analysis)
  ├── rating: 1-5
  ├── date, device_type, brand

AppAnalysis (Layer 1 + 2 output)
  ├── monthly_batches: JSON — Layer 1 output per month
  ├── pain_points: JSON — Layer 2 unified top 20
  ├── loves: JSON — Layer 2 unified top 20
  ├── feature_requests: JSON — Layer 2 unified top 20
  ├── top_review_excerpts: JSON — best quotes per theme
  ├── summary_text: Layer 2 PM narrative
  └── quality_score: float 0-1

Analysis (Layer 3 output)
  ├── project_id
  ├── sentiment_trend: JSON — combined sentiment per app per month
  └── combined_summary: cross-app PM narrative
```

---

## Eval Writing Guide

When writing evals for each agent, use these quality metrics as the baseline:

### Layer 1 — Monthly Batch Agent Evals
- **Pain point specificity** — themes should be ≥ 2 words and specific (not "bad", "slow")
- **Volume plausibility** — volumes should sum to roughly the review count
- **Excerpt relevance** — excerpts should clearly support the theme
- **Sentiment accuracy** — compare positive_percent against star rating distribution

### Layer 2 — App Synthesis Agent Evals
- **Theme deduplication** — no two themes should be semantically identical
- **Volume consistency** — unified volume should be ≥ highest monthly volume for that theme
- **Summary actionability** — summary should contain specific recommendations, not generic statements
- **Coverage** — top themes should appear in monthly_batches data

### Layer 3 — Cross-App Synthesis Agent Evals
- **Shared pain point validity** — each shared pain point must appear in ≥ 2 app analyses
- **Differentiator accuracy** — differentiators must be supported by loves data
- **Summary length and depth** — must be 8-12 sentences with specific app references
- **Sentiment trend accuracy** — compare combined trend against raw rating averages per month