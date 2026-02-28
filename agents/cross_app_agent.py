# agents/cross_app_agent.py
# Layer 3 analysis — combines all app-level results into a final cross-app summary
# Generates sentiment trend data and final PM summary

from database import SessionLocal
from models import Project, App, Review, AppAnalysis, Analysis
from services.grok import call_grok_sync, parse_json_response
from collections import defaultdict
import json
import time
import traceback


def calculate_sentiment_trend(db, apps, monthly_batches_per_app):
    sentiment_trend = {}

    for app in apps:
        print(f"  📊 Calculating sentiment trend for {app.name}")

        all_reviews = db.query(Review)\
            .filter(Review.app_id == app.id)\
            .all()

        monthly_ratings = defaultdict(list)
        for review in all_reviews:
            month_key = review.date.strftime("%Y-%m")
            monthly_ratings[month_key].append(review.rating)

        grok_monthly = monthly_batches_per_app.get(app.id, {})

        all_months = sorted(set(
            list(monthly_ratings.keys()) + list(grok_monthly.keys())
        ))

        app_trend = []

        for month_key in all_months:
            ratings = monthly_ratings.get(month_key, [])
            if ratings:
                positive_ratings = [r for r in ratings if r >= 4]
                negative_ratings = [r for r in ratings if r <= 2]
                rating_positive  = (len(positive_ratings) / len(ratings)) * 100
                rating_negative  = (len(negative_ratings) / len(ratings)) * 100
            else:
                rating_positive = 0
                rating_negative = 0

            grok_data      = grok_monthly.get(month_key, {})
            grok_sentiment = grok_data.get("sentiment", {})
            grok_positive  = grok_sentiment.get("positive_percent", 0) or 0
            grok_negative  = grok_sentiment.get("negative_percent", 0) or 0

            if ratings and grok_positive:
                combined_positive = (rating_positive * 0.6) + (grok_positive * 0.4)
                combined_negative = (rating_negative * 0.6) + (grok_negative * 0.4)
            elif ratings:
                combined_positive = rating_positive
                combined_negative = rating_negative
            elif grok_positive:
                combined_positive = grok_positive
                combined_negative = grok_negative
            else:
                combined_positive = 0
                combined_negative = 0

            app_trend.append({
                "month":         month_key,
                "positive":      round(combined_positive, 1),
                "negative":      round(combined_negative, 1),
                "total_reviews": len(ratings)
            })

        sentiment_trend[app.name] = app_trend
        print(f"  ✅ {len(app_trend)} months of sentiment data for {app.name}")

    return sentiment_trend


def run_cross_app_synthesis(project_id: str):
    print(f"🌐 Cross-app synthesis started for project {project_id}")
    db = SessionLocal()

    try:
        project = db.query(Project).filter(Project.id == project_id).first()
        if not project:
            print(f"❌ Project {project_id} not found")
            return

        project.current_status_label = "Generating cross-app insights..."
        project.progress_percent     = 85
        db.commit()

        apps = project.apps

        app_summaries            = []
        monthly_batches_per_app  = {}

        for app in apps:
            app_analysis = db.query(AppAnalysis).filter(AppAnalysis.app_id == app.id).first()
            if not app_analysis:
                continue

            monthly_batches_per_app[app.id] = json.loads(app_analysis.monthly_batches)

            app_summaries.append({
                "app_name":        app.name,
                "pain_points":     json.loads(app_analysis.pain_points)[:10],
                "loves":           json.loads(app_analysis.loves)[:10],
                "feature_requests": json.loads(app_analysis.feature_requests)[:10],
                "summary":         app_analysis.summary_text
            })

        if not app_summaries:
            print("⚠️ No app analyses found — skipping cross-app synthesis")
            return

        # Step 1 — calculate sentiment trend
        print("\n📈 Calculating sentiment trend...")
        sentiment_trend = calculate_sentiment_trend(db, apps, monthly_batches_per_app)

        # Step 2 — generate cross-app PM summary via Grok
        print("\n🤖 Generating cross-app PM summary...")

        summaries_block = json.dumps(app_summaries, indent=2)
        app_name_list   = ", ".join([s["app_name"] for s in app_summaries])

        prompt = f"""You are a senior product manager. Below are analysis results for {len(app_summaries)} apps from the same store.

APP ANALYSIS DATA:
{summaries_block}

Write a comprehensive cross-app PM summary (8-12 sentences) covering:
1. Overall sentiment patterns across all apps
2. Shared pain points appearing across multiple apps
3. Unique differentiators — what each app does better than others
4. Common feature gaps across apps
5. Statistical highlights and trends
6. Actionable recommendations for a PM

CRITICAL RULES:
- combined_summary MUST mention these exact app names: {app_name_list}
- combined_summary must be 8-12 sentences
- shared_pain_points: only issues appearing in 2+ apps
- differentiators: one key differentiator per app, keyed by exact app name
- common_feature_gaps: top 5 maximum
- Return ONLY valid JSON with no markdown

{{
    "combined_summary": "<8-12 sentence summary mentioning {app_name_list}>",
    "shared_pain_points": ["<pain point in 2+ apps>"],
    "differentiators": {{
        "{app_summaries[0]['app_name']}": "<unique strength>"
    }},
    "common_feature_gaps": ["<feature requested across apps>"]
}}"""

        max_retries = 3
        result      = None

        for attempt in range(max_retries):
            try:
                response = call_grok_sync(prompt, max_tokens=4000)
                result   = parse_json_response(response)
                break
            except Exception as e:
                print(f"  ⚠️ Attempt {attempt + 1} failed: {e}")
                if attempt < max_retries - 1:
                    time.sleep(5)
                else:
                    raise

        if not result:
            raise ValueError("Cross-app synthesis returned no result")

        quality = check_cross_app_quality(result)
        print(f"✅ Cross-app quality score: {quality:.2f}")

        if quality < 0.7:
            print("⚠️ Quality below 0.7 — retrying...")
            response = call_grok_sync(prompt, max_tokens=4000)
            result   = parse_json_response(response)
            quality  = check_cross_app_quality(result)
            print(f"✅ Retry quality score: {quality:.2f}")

        # Save to Analysis table
        analysis = db.query(Analysis).filter(Analysis.project_id == project_id).first()
        if not analysis:
            analysis = Analysis(
                project_id          = project_id,
                sentiment_trend     = json.dumps(sentiment_trend),
                combined_summary    = result.get("combined_summary", ""),
                quality_score       = quality,
                differentiators     = json.dumps(result.get("differentiators", {})),
                shared_pain_points  = json.dumps(result.get("shared_pain_points", [])),
            )
            db.add(analysis)
        else:
            analysis.sentiment_trend    = json.dumps(sentiment_trend)
            analysis.combined_summary   = result.get("combined_summary", "")
            analysis.quality_score      = quality
            analysis.differentiators    = json.dumps(result.get("differentiators", {}))
            analysis.shared_pain_points = json.dumps(result.get("shared_pain_points", []))

        db.commit()
        print(f"✅ Cross-app synthesis saved")

        project.progress_percent     = 95
        project.current_status_label = "Finalising report..."
        db.commit()

    except Exception as e:
        print(f"❌ Cross-app synthesis error: {e}")
        traceback.print_exc()
        raise

    finally:
        db.close()


def check_cross_app_quality(result):
    if not result:
        return 0.0

    score   = 1.0
    summary = result.get("combined_summary", "")

    if len(summary) < 200:
        score -= 0.4
    if not result.get("shared_pain_points"):
        score -= 0.2
    if not result.get("differentiators"):
        score -= 0.2
    if not result.get("common_feature_gaps"):
        score -= 0.1

    return max(0.0, score)