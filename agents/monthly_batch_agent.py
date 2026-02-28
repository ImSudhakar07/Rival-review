# agents/monthly_batch_agent.py
# Layer 1 analysis — processes reviews month by month for each app
# Calls Grok API once per month to extract pain points, loves, feature requests

from database import SessionLocal
from models import Project, App, Review, AppAnalysis
from services.grok import call_grok_sync, parse_json_response
from datetime import datetime
from collections import defaultdict
import json
import time
import traceback

def get_sampled_reviews(db, app, project):
    if app.sampling_strategy == "newest":
        reviews = db.query(Review)\
            .filter(Review.app_id == app.id)\
            .filter(Review.text != None)\
            .filter(Review.text != "")\
            .order_by(Review.date.desc())\
            .limit(app.selected_count)\
            .all()
        return reviews

    else:
        all_reviews = db.query(Review)\
            .filter(Review.app_id == app.id)\
            .filter(Review.text != None)\
            .filter(Review.text != "")\
            .order_by(Review.date.desc())\
            .all()

        if not all_reviews:
            return []

        monthly_groups = defaultdict(list)
        for review in all_reviews:
            month_key = review.date.strftime("%Y-%m")
            monthly_groups[month_key].append(review)

        total_months = len(monthly_groups)
        if total_months == 0:
            return []

        per_month = max(1, app.selected_count // total_months)

        sampled = []
        for month_key in sorted(monthly_groups.keys()):
            month_reviews = monthly_groups[month_key][:per_month]
            sampled.extend(month_reviews)

        return sampled[:app.selected_count]


def group_reviews_by_month(reviews):
    monthly = defaultdict(list)
    for review in reviews:
        month_key = review.date.strftime("%Y-%m")
        monthly[month_key].append(review)
    return dict(sorted(monthly.items()))


def analyze_month(app_name, month_key, reviews, app_id=None, project_id=None):
    review_texts = []
    for r in reviews:
        if r.text and r.text.strip():
            review_texts.append(f"[{r.rating}★] {r.text.strip()}")

    if not review_texts:
        return None

    review_texts  = review_texts[:500]
    reviews_block = "\n".join(review_texts)

    date_obj      = datetime.strptime(month_key, "%Y-%m")
    month_display = date_obj.strftime("%B %Y")

    prompt = f"""You are a senior product analyst. Analyse the following {len(review_texts)} app store reviews for {app_name} from {month_display}.

REVIEWS:
{reviews_block}

Extract the following and return ONLY as valid JSON with no markdown, no explanation, no preamble:

{{
    "month": "{month_key}",
    "review_count": {len(review_texts)},
    "sentiment": {{
        "positive_percent": <number 0-100>,
        "negative_percent": <number 0-100>
    }},
    "pain_points": [
        {{
            "theme": "<specific theme name>",
            "volume": <estimated number of reviews mentioning this>,
            "excerpts": ["<exact quote 1>", "<exact quote 2>", "<exact quote 3>"]
        }}
    ],
    "loves": [
        {{
            "theme": "<specific theme name>",
            "volume": <estimated number>,
            "excerpts": ["<exact quote 1>", "<exact quote 2>", "<exact quote 3>"]
        }}
    ],
    "feature_requests": [
        {{
            "theme": "<specific feature request>",
            "volume": <estimated number>,
            "excerpts": ["<exact quote 1>", "<exact quote 2>", "<exact quote 3>"]
        }}
    ]
}}

Rules:
- Return top 10 items per category maximum
- pain_points: specific problems users complain about (not generic like "bad app")
- loves: specific things users praise
- feature_requests: specific features users want added
- excerpts: use exact words from the reviews, max 100 characters each
- sentiment: positive = 4-5 star reviews, negative = 1-2 star reviews
- Return ONLY the JSON object, nothing else"""

    response = call_grok_sync(
        prompt,
        max_tokens = 3000,
        agent_name = "monthly_batch_agent",
        app_id     = app_id,
        project_id = project_id,
    )
    return parse_json_response(response)


def check_monthly_quality(result):
    if not result:
        return 0.0

    score       = 1.0
    pain_points = result.get("pain_points", [])
    loves       = result.get("loves", [])
    sentiment   = result.get("sentiment", {})

    if len(pain_points) < 3:
        score -= 0.3
    if len(loves) < 3:
        score -= 0.2
    if not sentiment.get("positive_percent") and not sentiment.get("negative_percent"):
        score -= 0.3
    for item in pain_points[:3]:
        if not item.get("excerpts"):
            score -= 0.1
            break

    return max(0.0, score)


def run_monthly_batch_analysis(project_id: str):
    print(f"🧠 Monthly batch analysis started for project {project_id}")
    db = SessionLocal()

    try:
        project = db.query(Project).filter(Project.id == project_id).first()
        if not project:
            print(f"❌ Project {project_id} not found")
            return

        apps       = project.apps
        total_apps = len(apps)
        print(f"📱 Processing {total_apps} app(s)")

        for app_index, app in enumerate(apps):
            print(f"\n📱 Processing app {app_index + 1}/{total_apps}: {app.name}")

            progress = 30 + int((app_index / total_apps) * 40)
            project.current_status_label = (
                f"Analysing {app.name}... ({app_index + 1} of {total_apps} apps)"
            )
            project.progress_percent = progress
            db.commit()

            reviews = get_sampled_reviews(db, app, project)
            print(f"📊 Using {len(reviews)} sampled reviews for {app.name}")

            if not reviews:
                print(f"⚠️ No reviews found for {app.name} — skipping")
                continue

            monthly_groups = group_reviews_by_month(reviews)
            print(f"📅 Processing {len(monthly_groups)} months")

            monthly_results = {}

            for month_key, month_reviews in monthly_groups.items():
                print(f"  🗓 Analysing {month_key} ({len(month_reviews)} reviews)...")

                try:
                    result = analyze_month(
                        app_name   = app.name,
                        month_key  = month_key,
                        reviews    = month_reviews,
                        app_id     = app.id,
                        project_id = project_id,
                    )

                    if result:
                        quality = check_monthly_quality(result)
                        print(f"  ✅ Quality score: {quality:.2f}")

                        if quality < 0.7:
                            print(f"  ⚠️ Quality below 0.7 — retrying...")
                            result = analyze_month(
                                app_name   = app.name,
                                month_key  = month_key,
                                reviews    = month_reviews,
                                app_id     = app.id,
                                project_id = project_id,
                            )
                            if result:
                                quality = check_monthly_quality(result)
                                print(f"  ✅ Retry quality score: {quality:.2f}")

                        monthly_results[month_key] = result

                except Exception as e:
                    print(f"  ❌ Error analysing {month_key}: {e}")
                    traceback.print_exc()

                time.sleep(0.5)

            # Save monthly batch results
            app_analysis = (
                db.query(AppAnalysis)
                .filter(AppAnalysis.app_id == app.id)
                .first()
            )
            if not app_analysis:
                app_analysis = AppAnalysis(
                    app_id              = app.id,
                    monthly_batches     = json.dumps(monthly_results),
                    pain_points         = json.dumps([]),
                    loves               = json.dumps([]),
                    feature_requests    = json.dumps([]),
                    top_review_excerpts = json.dumps({}),
                    summary_text        = ""
                )
                db.add(app_analysis)
            else:
                app_analysis.monthly_batches = json.dumps(monthly_results)

            db.commit()
            print(f"✅ Monthly batches saved for {app.name}")

            if app_index < total_apps - 1:
                time.sleep(1)

        print(f"\n✅ Monthly batch analysis complete for all apps")

    except Exception as e:
        print(f"❌ Monthly batch analysis error: {e}")
        traceback.print_exc()
        raise

    finally:
        db.close()