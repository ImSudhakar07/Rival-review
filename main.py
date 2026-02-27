# main.py
# This is the main entry point of our FastAPI application
# It creates the app, registers all routes, and serves HTML pages

from fastapi import FastAPI, Request
from fastapi.templating import Jinja2Templates
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse, Response
from database import engine, Base
import models

# ─────────────────────────────────────────────
# CREATE FASTAPI APP
# ─────────────────────────────────────────────
app = FastAPI(
    title="RivalReview",
    description="AI-powered competitor app store review analyser"
)

# ─────────────────────────────────────────────
# CREATE DATABASE TABLES ON STARTUP
# ─────────────────────────────────────────────
Base.metadata.create_all(bind=engine)

# ─────────────────────────────────────────────
# SERVE STATIC FILES
# ─────────────────────────────────────────────
app.mount("/static", StaticFiles(directory="static"), name="static")

# ─────────────────────────────────────────────
# SETUP JINJA2 TEMPLATES
# ─────────────────────────────────────────────
templates = Jinja2Templates(directory="templates")

# ─────────────────────────────────────────────
# PAGE ROUTES
# ─────────────────────────────────────────────

@app.get("/", response_class=HTMLResponse)
async def home(request: Request):
    return templates.TemplateResponse("home.html", {
        "request": request
    })

@app.get("/dashboard", response_class=HTMLResponse)
async def dashboard(request: Request):
    return templates.TemplateResponse("dashboard.html", {
        "request": request
    })

@app.get("/dashboard/confirm/{project_id}", response_class=HTMLResponse)
async def confirm_volume(request: Request, project_id: str):
    return templates.TemplateResponse("confirm.html", {
        "request": request,
        "project_id": project_id
    })

@app.get("/results/{project_id}", response_class=HTMLResponse)
async def results(request: Request, project_id: str):
    return templates.TemplateResponse("results.html", {
        "request": request,
        "project_id": project_id
    })

# ─────────────────────────────────────────────
# EXCEL EXPORT ROUTE
# ─────────────────────────────────────────────

@app.get("/api/export/{project_id}")
def export_excel(project_id: str):
    from services.excel_export import generate_excel
    data = generate_excel(project_id)
    filename = f"rivalreview_{project_id[:8]}.xlsx"
    return Response(
        content=data,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename={filename}"}
    )

# ─────────────────────────────────────────────
# INCLUDE API ROUTERS
# ─────────────────────────────────────────────

from routers import settings, scrape, projects
app.include_router(settings.router, prefix="/api")
app.include_router(scrape.router, prefix="/api")
app.include_router(projects.router, prefix="/api")