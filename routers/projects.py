# routers/projects.py
# Handles all API routes related to projects (create, fetch, delete, cancel, retry)

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from sqlalchemy.orm import Session
from database import get_db, SessionLocal
from models import Project, App, Analysis, AppAnalysis, Review
from pydantic import BaseModel
from typing import List, Optional
from datetime import datetime
import json
import threading
import traceback

router = APIRouter()

# ─────────────────────────────────────────────
# REQUEST MODELS
# ─────────────────────────────────────────────

class AppInput(BaseModel):
    app_id: str
    name: str
    thumbnail_url: str
    store_url: str

class ProjectCreate(BaseModel):
    name: str
    store: str
    period_type: str
    period_start: str
    period_end: str
    apps: List[AppInput]

class VolumeInput(BaseModel):
    app_id: str
    selected_count: int
    strategy: str = "balanced"

class VolumeConfirm(BaseModel):
    volumes: List[VolumeInput]

# ─────────────────────────────────────────────
# HELPER FUNCTIONS
# ─────────────────────────────────────────────

def project_to_dict(project: Project):
    return {
        "id": project.id,
        "name": project.name,
        "store": project.store,
        "period_type": project.period_type,
        "period_start": project.period_start.isoformat(),
        "period_end": project.period_end.isoformat(),
        "status": project.status,
        "progress_percent": project.progress_percent,
        "current_status_label": project.current_status_label,
        "error_message": project.error_message,
        "created_at": project.created_at.isoformat(),
        "apps": [
            {
                "id": app.id,
                "app_id": app.app_id,
                "name": app.name,
                "thumbnail_url": app.thumbnail_url,
                "store_url": app.store_url,
                "review_count": app.review_count,
                "selected_count": app.selected_count,
                "sampling_strategy": app.sampling_strategy
            }
            for app in project.apps
        ]
    }


def run_analysis_pipeline(project_id: str):
    from agents.monthly_batch_agent import run_monthly_batch_analysis
    from agents.app_synthesis_agent import run_app_synthesis
    from agents.cross_app_agent import run_cross_app_synthesis

    db = SessionLocal()

    try:
        project = db.query(Project).filter(Project.id == project_id).first()
        if not project:
            return

        project.status = "analysing"
        project.progress_percent = 30
        project.current_status_label = "Starting AI analysis..."
        db.commit()
        db.close()

        # Step 9 — monthly batch analysis
        run_monthly_batch_analysis(project_id)

        # Step 10 — app synthesis
        run_app_synthesis(project_id)

        # Step 11 — cross-app synthesis
        run_cross_app_synthesis(project_id)

        # mark as completed
        db = SessionLocal()
        try:
            project = db.query(Project).filter(Project.id == project_id).first()
            if project:
                project.status = "completed"
                project.progress_percent = 100
                project.current_status_label = "Analysis complete!"
                db.commit()
        finally:
            db.close()

        print(f"✅ Analysis pipeline complete for project {project_id}")

    except Exception as e:
        print(f"❌ Analysis pipeline error: {e}")
        traceback.print_exc()
        db = SessionLocal()
        try:
            project = db.query(Project).filter(Project.id == project_id).first()
            if project:
                project.status = "failed"
                project.error_message = str(e)
                project.current_status_label = "Analysis failed"
                db.commit()
        finally:
            db.close()

# ─────────────────────────────────────────────
# ROUTES
# ─────────────────────────────────────────────

@router.post("/projects")
def create_project(payload: ProjectCreate, db: Session = Depends(get_db)):
    from agents.scraping_agent import run_scraping

    if len(payload.apps) == 0:
        raise HTTPException(status_code=400, detail="At least one app is required.")
    if len(payload.apps) > 5:
        raise HTTPException(status_code=400, detail="Maximum 5 apps allowed.")

    try:
        period_start = datetime.fromisoformat(payload.period_start.replace("Z", "+00:00"))
        period_end = datetime.fromisoformat(payload.period_end.replace("Z", "+00:00"))
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid date format.")

    project = Project(
        name=payload.name,
        store=payload.store,
        period_type=payload.period_type,
        period_start=period_start,
        period_end=period_end,
        status="scraping",
        progress_percent=0,
        current_status_label="Starting scraping..."
    )
    db.add(project)
    db.flush()

    for app_input in payload.apps:
        app = App(
            project_id=project.id,
            app_id=app_input.app_id,
            name=app_input.name,
            thumbnail_url=app_input.thumbnail_url,
            store_url=app_input.store_url
        )
        db.add(app)

    db.commit()
    db.refresh(project)

    thread = threading.Thread(target=run_scraping, args=(project.id,))
    thread.daemon = True
    thread.start()

    return project_to_dict(project)


@router.get("/projects")
def get_projects(
    page: int = 1,
    limit: int = 10,
    store: Optional[str] = None,
    year: Optional[int] = None,
    search: Optional[str] = None,
    db: Session = Depends(get_db)
):
    query = db.query(Project)

    if store:
        query = query.filter(Project.store == store)
    if year:
        query = query.filter(
            Project.created_at >= datetime(year, 1, 1),
            Project.created_at < datetime(year + 1, 1, 1)
        )
    if search:
        query = query.filter(Project.name.ilike(f"%{search}%"))

    total = query.count()
    projects = query.order_by(Project.created_at.desc())\
                   .offset((page - 1) * limit)\
                   .limit(limit)\
                   .all()

    return {
        "total": total,
        "page": page,
        "limit": limit,
        "projects": [project_to_dict(p) for p in projects]
    }


@router.get("/projects/{project_id}")
def get_project(project_id: str, db: Session = Depends(get_db)):
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found.")
    return project_to_dict(project)


@router.get("/projects/{project_id}/progress")
def get_project_progress(project_id: str, db: Session = Depends(get_db)):
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found.")
    return {
        "status": project.status,
        "progress_percent": project.progress_percent,
        "current_status_label": project.current_status_label,
        "error_message": project.error_message
    }


@router.post("/projects/{project_id}/confirm-volume")
def confirm_volume(project_id: str, payload: VolumeConfirm, db: Session = Depends(get_db)):
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found.")

    if project.status != "awaiting_confirmation":
        raise HTTPException(status_code=400, detail="Project is not awaiting confirmation.")

    for volume in payload.volumes:
        app = db.query(App).filter(
            App.id == volume.app_id,
            App.project_id == project_id
        ).first()
        if app:
            app.selected_count = volume.selected_count
            app.sampling_strategy = volume.strategy

    project.status = "analysing"
    project.progress_percent = 30
    project.current_status_label = "Starting analysis..."
    db.commit()

    thread = threading.Thread(target=run_analysis_pipeline, args=(project_id,))
    thread.daemon = True
    thread.start()

    return {"success": True}


@router.post("/projects/{project_id}/cancel")
def cancel_project(project_id: str, db: Session = Depends(get_db)):
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found.")

    if project.status not in ["scraping", "analysing", "awaiting_confirmation"]:
        raise HTTPException(status_code=400, detail="Only in-progress projects can be cancelled.")

    project.status = "cancelled"
    project.current_status_label = "Cancelled by user"
    db.commit()

    db.query(Review).filter(
        Review.app_id.in_(
            db.query(App.id).filter(App.project_id == project_id)
        )
    ).delete(synchronize_session=False)

    db.commit()
    return {"success": True}


@router.post("/projects/{project_id}/retry")
def retry_project(project_id: str, db: Session = Depends(get_db)):
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found.")

    if project.status != "failed":
        raise HTTPException(status_code=400, detail="Only failed projects can be retried.")

    project.status = "scraping"
    project.progress_percent = 0
    project.current_status_label = "Restarting..."
    project.error_message = None
    db.commit()

    return {"success": True}


@router.delete("/projects/{project_id}")
def delete_project(project_id: str, db: Session = Depends(get_db)):
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found.")

    db.delete(project)
    db.commit()

    return {"success": True}


@router.get("/projects/{project_id}/results")
def get_project_results(project_id: str, db: Session = Depends(get_db)):
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found.")

    if project.status != "completed":
        raise HTTPException(status_code=400, detail="Project analysis is not complete yet.")

    analysis = db.query(Analysis).filter(Analysis.project_id == project_id).first()

    apps_data = []
    for app in project.apps:
        app_analysis = db.query(AppAnalysis).filter(AppAnalysis.app_id == app.id).first()
        if app_analysis:
            apps_data.append({
                "id": app.id,
                "name": app.name,
                "thumbnail_url": app.thumbnail_url,
                "review_count": app.review_count,
                "selected_count": app.selected_count,
                "pain_points": json.loads(app_analysis.pain_points),
                "loves": json.loads(app_analysis.loves),
                "feature_requests": json.loads(app_analysis.feature_requests),
                "top_review_excerpts": json.loads(app_analysis.top_review_excerpts),
                "summary_text": app_analysis.summary_text
            })

    return {
        "project": project_to_dict(project),
        "sentiment_trend": json.loads(analysis.sentiment_trend) if analysis else {},
        "combined_summary": analysis.combined_summary if analysis else "",
        "apps": apps_data
    }