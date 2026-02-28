# agents/app_synthesis_agent.py

from database import SessionLocal
from models import Project, AppAnalysis
from services.grok import call_grok_sync, parse_json_response
import json
import time
import traceback


def run_app_synthesis(project_id: str):
    print(f"🔬 App synthesis started for project {project_id}")
    db = SessionLocal()

    try:
        project = db.query(Project).filter(Project.id == project_id).first()
        if not project:
            print(f"❌ Project {project_id} not found")
            return

        apps       = project.apps
        total_apps = len(apps)

        for app_index, app in enumerate(apps):
            print(f"\n📱 Synthesising app {app_index + 1}/{total_apps}: {app.name}")

            progress = 70 + int((app_index / total_apps) * 15)
            project.current_status_label = (
                f"Synthesising {app.name}... ({app_index + 1} of {total_apps} apps)"
            )
            project.progress_percent = progress
            db.commit()

            app_analysis = (
                db.query(AppAnalysis)
                .filter(AppAnalysis.app_id == app.id)
                .first()
            )

            if not app_analysis:
                print(f"⚠️ No monthly batches found for {app.name}")
                continue

            monthly_batches = json.loads(app_analysis.monthly_batches or "[]")

            if not monthly_batches:
                print(f"⚠️ Empty monthly batches for {app.name}")
                continue

            monthly_summary = json.dumps(monthly_batches, indent=2)

            prompt = f"""You are a senior product analyst. Below are monthly analysis results for {app.name}.

MONTHLY ANALYSIS DATA:
{monthly_summary}

Your tasks:
1. Unify theme names across months into canonical names
2. Sum volumes across all months for each unified theme
3. Rank pain points by total volume (top 20, highest volume first)
4. Rank loves by total volume (top 20, highest volume first)
5. Rank feature requests by total volume (top 20, highest volume first)
6. Collect best excerpts for top themes
7. Write actionable PM summary (5-8 sentences) that mentions specific theme names

CRITICAL RULES:
- "volume" must be the SUM of that theme's volume across all months it appeared
- Lists MUST be sorted by volume descending — highest volume at position 0
- Every item MUST have "theme" (2+ words), "volume" (integer >= 1), "excerpts" (2-3 quotes)
- The summary MUST reference at least 2 specific theme names from pain_points

Return ONLY valid JSON:

{{
    "pain_points": [
        {{"theme": "App crashes on startup", "volume": 42, "excerpts": ["quote 1", "quote 2"]}}
    ],
    "loves": [
        {{"theme": "Clean reading interface", "volume": 38, "excerpts": ["quote 1", "quote 2"]}}
    ],
    "feature_requests": [
        {{"theme": "Offline reading mode", "volume": 25, "excerpts": ["quote 1", "quote 2"]}}
    ],
    "top_review_excerpts": {{}},
    "summary_text": ""
}}
"""

            print("  🤖 Calling Grok for synthesis...")

            # ---------- GROK RETRIES ----------
            max_retries = 3
            result      = None

            for attempt in range(max_retries):
                try:
                    response = call_grok_sync(
                        prompt,
                        max_tokens = 6000,
                        agent_name = "app_synthesis_agent",
                        app_id     = app.id,
                        project_id = project_id,
                    )
                    result = parse_json_response(response)
                    break
                except Exception as e:
                    print(f"  ⚠️ Attempt {attempt + 1} failed: {e}")
                    if attempt < max_retries - 1:
                        time.sleep(5)
                    else:
                        raise

            # ---------- QUALITY CHECK ----------
            quality = check_synthesis_quality(result)
            print(f"  ✅ Quality score: {quality:.2f}")

            if quality < 0.7:
                print("  ⚠️ Low quality — retrying once...")
                response = call_grok_sync(
                    prompt,
                    max_tokens = 6000,
                    agent_name = "app_synthesis_agent",
                    app_id     = app.id,
                    project_id = project_id,
                )
                result  = parse_json_response(response)
                quality = check_synthesis_quality(result)
                print(f"  ✅ Retry quality score: {quality:.2f}")

            # ---------- FORCE SORT BY VOLUME ----------
            for category in ("pain_points", "loves", "feature_requests"):
                items = result.get(category, [])
                if isinstance(items, list):
                    result[category] = sorted(
                        items,
                        key=lambda x: x.get("volume", 0) if isinstance(x, dict) else 0,
                        reverse=True
                    )

            # ---------- SAVE RESULTS ----------
            app_analysis.pain_points         = json.dumps(result.get("pain_points", []))
            app_analysis.loves               = json.dumps(result.get("loves", []))
            app_analysis.feature_requests    = json.dumps(result.get("feature_requests", []))
            app_analysis.top_review_excerpts = json.dumps(result.get("top_review_excerpts", {}))
            app_analysis.summary_text        = result.get("summary_text", "")
            app_analysis.quality_score       = quality

            db.commit()

            print(f"  ✅ App synthesis saved for {app.name}")
            print(f"  📊 Pain points: {len(result.get('pain_points', []))}")
            print(f"  💚 Loves: {len(result.get('loves', []))}")
            print(f"  💡 Feature requests: {len(result.get('feature_requests', []))}")

            if app_index < total_apps - 1:
                time.sleep(1)

        print("\n✅ App synthesis complete for all apps")

    except Exception as e:
        db.rollback()
        print(f"❌ App synthesis error: {e}")
        traceback.print_exc()
        raise

    finally:
        db.close()


def check_synthesis_quality(result):
    if not result:
        return 0.0

    score            = 1.0
    pain_points      = result.get("pain_points", [])
    loves            = result.get("loves", [])
    feature_requests = result.get("feature_requests", [])
    summary          = result.get("summary_text", "")

    if len(pain_points) < 5:
        score -= 0.2
    if len(loves) < 5:
        score -= 0.2
    if len(feature_requests) < 3:
        score -= 0.2
    if len(summary) < 100:
        score -= 0.2
    if not result.get("top_review_excerpts"):
        score -= 0.1

    return max(0.0, score)