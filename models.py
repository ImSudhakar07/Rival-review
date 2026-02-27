# models.py
# This file defines all database tables as Python classes
# Each class here becomes a table in our SQLite database

from sqlalchemy import Column, String, Integer, Float, DateTime, Text, ForeignKey
from sqlalchemy.orm import relationship
from database import Base
from datetime import datetime
import uuid

def generate_id():
    return str(uuid.uuid4())


class Project(Base):
    __tablename__ = "projects"

    id                   = Column(String, primary_key=True, default=generate_id)
    name                 = Column(String, nullable=False)
    store                = Column(String, nullable=False)
    period_type          = Column(String, nullable=False)
    period_start         = Column(DateTime, nullable=False)
    period_end           = Column(DateTime, nullable=False)
    status               = Column(String, default="scraping")
    progress_percent     = Column(Integer, default=0)
    current_status_label = Column(String, default="")
    error_message        = Column(Text, nullable=True)
    created_at           = Column(DateTime, default=datetime.utcnow)

    apps     = relationship("App", back_populates="project", cascade="all, delete")
    analysis = relationship("Analysis", back_populates="project", uselist=False, cascade="all, delete")


class App(Base):
    __tablename__ = "apps"

    id                = Column(String, primary_key=True, default=generate_id)
    project_id        = Column(String, ForeignKey("projects.id", ondelete="CASCADE"))
    app_id            = Column(String, nullable=False)
    name              = Column(String, nullable=False)
    thumbnail_url     = Column(String, nullable=False)
    store_url         = Column(String, nullable=False)
    review_count      = Column(Integer, default=0)
    selected_count    = Column(Integer, default=0)
    sampling_strategy = Column(String, default="balanced")

    project      = relationship("Project", back_populates="apps")
    reviews      = relationship("Review", back_populates="app", cascade="all, delete")
    app_analysis = relationship("AppAnalysis", back_populates="app", uselist=False, cascade="all, delete")


class Review(Base):
    __tablename__ = "reviews"

    id          = Column(String, primary_key=True, default=generate_id)
    app_id      = Column(String, ForeignKey("apps.id", ondelete="CASCADE"))
    text        = Column(Text, nullable=True)
    rating      = Column(Integer, nullable=False)
    date        = Column(DateTime, nullable=False)
    device_type = Column(String, nullable=True)
    brand       = Column(String, nullable=True)

    app = relationship("App", back_populates="reviews")


class AppAnalysis(Base):
    __tablename__ = "app_analyses"

    id                  = Column(String, primary_key=True, default=generate_id)
    app_id              = Column(String, ForeignKey("apps.id", ondelete="CASCADE"), unique=True)
    monthly_batches     = Column(Text, nullable=False)
    pain_points         = Column(Text, nullable=False)
    loves               = Column(Text, nullable=False)
    feature_requests    = Column(Text, nullable=False)
    top_review_excerpts = Column(Text, nullable=False)
    summary_text        = Column(Text, nullable=False)
    quality_score       = Column(Float, nullable=True)

    app = relationship("App", back_populates="app_analysis")


class Analysis(Base):
    __tablename__ = "analyses"

    id                  = Column(String, primary_key=True, default=generate_id)
    project_id          = Column(String, ForeignKey("projects.id", ondelete="CASCADE"), unique=True)
    sentiment_trend     = Column(Text, nullable=False)
    combined_summary    = Column(Text, nullable=False)
    quality_score       = Column(Float, nullable=True)
    differentiators     = Column(Text, nullable=True)
    shared_pain_points  = Column(Text, nullable=True)

    project = relationship("Project", back_populates="analysis")


class AgentMetrics(Base):
    __tablename__ = "agent_metrics"

    id                = Column(String, primary_key=True, default=generate_id)
    agent_name        = Column(String, nullable=False)
    app_id            = Column(String, nullable=True)
    project_id        = Column(String, nullable=True)
    prompt_tokens     = Column(Integer, nullable=False, default=0)
    completion_tokens = Column(Integer, nullable=False, default=0)
    total_tokens      = Column(Integer, nullable=False, default=0)
    duration_seconds  = Column(Float, nullable=False, default=0.0)
    cost_usd          = Column(Float, nullable=False, default=0.0)
    called_at         = Column(DateTime, default=datetime.utcnow)


class Settings(Base):
    __tablename__ = "settings"

    id    = Column(String, primary_key=True, default=generate_id)
    key   = Column(String, unique=True, nullable=False)
    value = Column(String, nullable=False)