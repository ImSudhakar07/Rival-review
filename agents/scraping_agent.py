# agents/scraping_agent.py
# Background scraping agent — fetches reviews for all apps in a project
# Runs in a separate thread so it doesn't block the server

from google_play_scraper import reviews as gplay_reviews, Sort
from app_store_scraper import AppStore
from database import SessionLocal
from models import Project, App, Review
from datetime import datetime
import time
import traceback

def update_project_status(db, project_id, status, progress, label, error=None):
    project = db.query(Project).filter(Project.id == project_id).first()
    if project:
        project.status = status
        project.progress_percent = progress
        project.current_status_label = label
        if error:
            project.error_message = error
        db.commit()
        print(f"📊 Status updated: {status} | {progress}% | {label}")

def scrape_play_store_reviews(app_id, period_start, period_end):
    print(f"🔍 Fetching Play Store reviews for {app_id}")
    all_reviews = []
    continuation_token = None

    while True:
        try:
            result, continuation_token = gplay_reviews(
                app_id,
                lang="en",
                country="us",
                sort=Sort.NEWEST,
                count=200,
                continuation_token=continuation_token
            )

            if not result:
                print("📭 No more reviews available")
                break

            print(f"📦 Fetched batch of {len(result)} reviews")

            filtered = []
            stop_fetching = False

            for review in result:
                review_date = review.get("at")

                if not review_date:
                    continue

                if hasattr(review_date, 'tzinfo') and review_date.tzinfo is not None:
                    review_date = review_date.replace(tzinfo=None)

                ps = period_start.replace(tzinfo=None) if hasattr(period_start, 'tzinfo') and period_start.tzinfo else period_start
                pe = period_end.replace(tzinfo=None) if hasattr(period_end, 'tzinfo') and period_end.tzinfo else period_end

                if review_date < ps:
                    stop_fetching = True
                    break

                if review_date <= pe:
                    filtered.append({
                        "text": review.get("content"),
                        # nullable=True in model — empty reviews kept for rating analysis
                        "rating": review.get("score", 0),
                        "date": review_date,
                        "device_type": None,
                        "brand": None
                    })

            all_reviews.extend(filtered)
            print(f"✅ {len(filtered)} reviews within date range (total so far: {len(all_reviews)})")

            if stop_fetching or not continuation_token:
                break

            time.sleep(0.5)

        except Exception as e:
            print(f"❌ Error fetching Play Store reviews batch: {e}")
            traceback.print_exc()
            break

    print(f"✅ Total Play Store reviews fetched: {len(all_reviews)}")
    return all_reviews

def scrape_app_store_reviews(app_id, app_name, period_start, period_end):
    print(f"🔍 Fetching App Store reviews for {app_id}")

    try:
        app_obj = AppStore(
            country="us",
            app_name=app_name,
            app_id=app_id
        )

        app_obj.review(how_many=1000)

        all_reviews = []
        for review in app_obj.reviews:
            review_date = review.get("date")

            if not review_date:
                continue

            if isinstance(review_date, str):
                review_date = datetime.fromisoformat(review_date)

            if hasattr(review_date, 'tzinfo') and review_date.tzinfo is not None:
                review_date = review_date.replace(tzinfo=None)

            ps = period_start.replace(tzinfo=None) if hasattr(period_start, 'tzinfo') and period_start.tzinfo else period_start
            pe = period_end.replace(tzinfo=None) if hasattr(period_end, 'tzinfo') and period_end.tzinfo else period_end

            if ps <= review_date <= pe:
                all_reviews.append({
                    "text": review.get("review"),
                    "rating": review.get("rating", 0),
                    "date": review_date,
                    "device_type": None,
                    "brand": None
                })

        print(f"✅ Total App Store reviews fetched: {len(all_reviews)}")
        return all_reviews

    except Exception as e:
        print(f"❌ Error fetching App Store reviews: {e}")
        traceback.print_exc()
        return []

def run_scraping(project_id: str):
    print(f"🚀 Scraping started for project {project_id}")
    db = SessionLocal()

    try:
        project = db.query(Project).filter(Project.id == project_id).first()
        if not project:
            print(f"❌ Project {project_id} not found in database")
            return

        print(f"✅ Project found: {project.name}")
        apps = project.apps
        total_apps = len(apps)
        print(f"📱 Total apps to scrape: {len(apps)}")

        update_project_status(
            db, project_id,
            status="scraping",
            progress=0,
            label=f"Starting scraping for {total_apps} app(s)..."
        )

        for index, app in enumerate(apps):
            print(f"\n📱 Scraping app {index + 1} of {total_apps}: {app.name}")

            # scraping uses 0-30% of progress bar
            app_progress_start = int((index / total_apps) * 30)

            update_project_status(
                db, project_id,
                status="scraping",
                progress=app_progress_start,
                label=f"Scraping {app.name}... ({index + 1} of {total_apps} apps)"
            )

            if project.store == "playstore":
                reviews = scrape_play_store_reviews(
                    app.app_id,
                    project.period_start,
                    project.period_end
                )
            else:
                reviews = scrape_app_store_reviews(
                    app.app_id,
                    app.name,
                    project.period_start,
                    project.period_end
                )

            print(f"💾 Saving {len(reviews)} reviews to database...")

            for review_data in reviews:
                review = Review(
                    app_id=app.id,
                    text=review_data["text"],
                    rating=review_data["rating"],
                    date=review_data["date"],
                    device_type=review_data.get("device_type"),
                    brand=review_data.get("brand")
                )
                db.add(review)

            app.review_count = len(reviews)
            db.commit()
            print(f"✅ Saved {len(reviews)} reviews for {app.name}")

            update_project_status(
                db, project_id,
                status="scraping",
                progress=app_progress_start + int(30 / total_apps),
                label=f"Scraped {len(reviews):,} reviews for {app.name}"
            )

            time.sleep(1)

        # scraping complete — 30%
        update_project_status(
            db, project_id,
            status="awaiting_confirmation",
            progress=30,
            label="Scraping complete — waiting for your review volume confirmation"
        )
        print(f"\n🎉 Scraping complete for project {project_id}")

    except Exception as e:
        print(f"\n❌ Scraping error for project {project_id}: {e}")
        traceback.print_exc()
        update_project_status(
            db, project_id,
            status="failed",
            progress=0,
            label="Scraping failed",
            error=str(e)
        )

    finally:
        db.close()
        print(f"🔒 DB session closed for project {project_id}")