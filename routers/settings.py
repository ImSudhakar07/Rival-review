# routers/settings.py
# Handles all API routes related to settings (API key management)

from fastapi import APIRouter, Depends, HTTPException
# APIRouter → creates a mini router we attach to the main app
# Depends   → FastAPI's dependency injection system
# HTTPException → raises HTTP errors with proper status codes

from sqlalchemy.orm import Session
# Session → our database session type

from database import get_db
# get_db → function that creates and closes DB sessions automatically

from models import Settings
# Settings → our settings table model

from pydantic import BaseModel
# BaseModel → used to define the shape of request/response data
# Pydantic validates that incoming data matches the expected shape

# create the router
# all routes defined here will be prefixed with /api (set in main.py)
router = APIRouter()

# ─────────────────────────────────────────────
# REQUEST/RESPONSE MODELS
# These define the shape of data coming in and going out
# ─────────────────────────────────────────────

class SettingCreate(BaseModel):
    # this defines what the request body must look like when saving a setting
    key: str    # e.g. "grok_api_key"
    value: str  # e.g. "xai-abc123..."

# ─────────────────────────────────────────────
# ROUTES
# ─────────────────────────────────────────────

@router.get("/settings/status")
def get_api_key_status(db: Session = Depends(get_db)):
    # Depends(get_db) → FastAPI automatically creates a DB session
    # and passes it to this function as "db"
    # when the function finishes, get_db() closes the session automatically

    setting = db.query(Settings).filter(Settings.key == "grok_api_key").first()
    # db.query(Settings) → SELECT * FROM settings
    # .filter(...)       → WHERE key = "grok_api_key"
    # .first()           → LIMIT 1, returns None if not found

    return {
        "connected": setting is not None and setting.value != "",
        # True if key exists and is not empty
        "service": "xAI (Grok)" if setting else None
    }

@router.post("/settings")
def save_setting(setting: SettingCreate, db: Session = Depends(get_db)):
    # setting: SettingCreate → FastAPI validates the request body
    # against our SettingCreate model automatically

    existing = db.query(Settings).filter(Settings.key == setting.key).first()

    if existing:
        # if key already exists, update it
        existing.value = setting.value
    else:
        # if key doesn't exist, create a new record
        new_setting = Settings(key=setting.key, value=setting.value)
        db.add(new_setting)
        # db.add() → stages the new record for insertion

    db.commit()
    # db.commit() → saves all staged changes to the database permanently
    # without commit(), changes are lost when the session closes

    return {"success": True}

@router.delete("/settings/{key}")
def delete_setting(key: str, db: Session = Depends(get_db)):
    # {key} → dynamic URL parameter, e.g. /api/settings/grok_api_key

    setting = db.query(Settings).filter(Settings.key == key).first()

    if not setting:
        raise HTTPException(status_code=404, detail="Setting not found")
        # HTTPException → returns a proper HTTP error response
        # status_code=404 → "Not Found"

    db.delete(setting)
    # db.delete() → stages this record for deletion

    db.commit()
    # commit → permanently removes it from the database

    return {"success": True}