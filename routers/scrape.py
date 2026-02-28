# routers/scrape.py
# Handles app metadata fetching and review scraping triggers

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from google_play_scraper import app as gplay_app
# gplay_app → fetches app details from Google Play Store
# we rename it to gplay_app to avoid conflict with FastAPI's "app" variable

from app_store_scraper import AppStore
# AppStore → fetches app details and reviews from Apple App Store

import re
# re → Python's built-in regular expressions library
# we use it to extract app IDs from URLs

router = APIRouter()

# ─────────────────────────────────────────────
# REQUEST MODEL
# ─────────────────────────────────────────────

class AppMetaRequest(BaseModel):
    url: str  # the URL pasted by the user

# ─────────────────────────────────────────────
# HELPER FUNCTIONS
# ─────────────────────────────────────────────

def extract_play_store_id(url: str):
    # extracts app ID from Play Store URL
    # example: https://play.google.com/store/apps/details?id=com.spotify.music
    # returns: "com.spotify.music"

    match = re.search(r"id=([a-zA-Z0-9._]+)", url)
    # re.search → looks for the pattern anywhere in the string
    # r"id=([a-zA-Z0-9._]+)" → find "id=" followed by letters, numbers, dots, underscores
    # the () creates a capture group — what's inside is what we extract

    if match:
        return match.group(1)
        # group(1) → returns the first capture group (the app ID)
    return None

def extract_app_store_id(url: str):
    # extracts app ID from App Store URL
    # example: https://apps.apple.com/us/app/spotify/id324684580
    # returns: "324684580"

    match = re.search(r"/id(\d+)", url)
    # \d+ → one or more digits

    if match:
        return match.group(1)
    return None

def detect_store(url: str):
    # detects which store the URL belongs to
    if "play.google.com" in url:
        return "playstore"
    elif "apps.apple.com" in url:
        return "appstore"
    return None

# ─────────────────────────────────────────────
# ROUTES
# ─────────────────────────────────────────────

@router.post("/scrape/app-meta")
async def get_app_meta(request: AppMetaRequest):
    url = request.url.strip()
    # .strip() → removes any accidental spaces at start/end

    # detect which store
    store = detect_store(url)
    if not store:
        raise HTTPException(
            status_code=400,
            detail="Invalid URL. Please paste a Google Play Store or Apple App Store URL."
        )
        # status_code=400 → "Bad Request" — the user sent invalid data

    try:
        if store == "playstore":
            app_id = extract_play_store_id(url)
            if not app_id:
                raise HTTPException(status_code=400, detail="Could not extract app ID from Play Store URL.")

            # fetch app details from Play Store
            result = gplay_app(
                app_id,
                lang="en",   # language: English
                country="us" # country: United States
            )

            return {
                "store": "playstore",
                "app_id": app_id,
                "name": result["title"],
                # result is a dict with all app details
                # "title" → app name e.g. "Spotify: Music and Podcasts"
                "thumbnail_url": result["icon"],
                # "icon" → URL of the app icon image
                "store_url": url,
                "rating": result.get("score", 0),
                # .get() → safely gets a value, returns 0 if not found
                "reviews_count": result.get("reviews", 0)
            }

        elif store == "appstore":
            app_id = extract_app_store_id(url)
            if not app_id:
                raise HTTPException(status_code=400, detail="Could not extract app ID from App Store URL.")

            # fetch app details from App Store
            app_obj = AppStore(
                country="us",
                app_name="",      # we don't know the name yet
                app_id=app_id
            )

            # app_store_scraper needs to fetch reviews to get app details
            # we fetch just 1 review to get the app metadata quickly
            app_obj.review(how_many=1)

            return {
                "store": "appstore",
                "app_id": app_id,
                "name": app_obj.app_name,
                "thumbnail_url": "",
                # App Store scraper doesn't provide icon URL directly
                # we'll handle this with a placeholder for now
                "store_url": url,
                "rating": 0,
                "reviews_count": 0
            }

    except HTTPException:
        raise
        # re-raise HTTP exceptions we created intentionally

    except Exception as e:
        # catch any unexpected errors from the scraper libraries
        raise HTTPException(
            status_code=500,
            detail=f"Failed to fetch app details: {str(e)}"
            # status_code=500 → "Internal Server Error"
        )