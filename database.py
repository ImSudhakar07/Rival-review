# database.py
# This file sets up the connection between our Python app and the SQLite database

from sqlalchemy import create_engine
# create_engine → creates the actual connection to the database

from sqlalchemy.orm import sessionmaker
# sessionmaker → creates database sessions (think of a session like opening 
# and closing a conversation with the database)

from sqlalchemy.orm import declarative_base
# declarative_base → a base class that all our database models will inherit from
# it's what makes a Python class become a database table

import os
from dotenv import load_dotenv
# load_dotenv → reads our .env file and loads the variables into the environment

load_dotenv()
# This line actually triggers the loading of .env variables
# After this line, os.environ has access to GROK_API_KEY, DATABASE_URL etc.

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./rivalreview.db")
# os.getenv reads DATABASE_URL from .env
# The second argument is a default value if DATABASE_URL is not found in .env

engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False}
    # check_same_thread=False is required for SQLite when using multiple threads
    # We need this because our background scraping/analysis jobs run in separate threads
)

SessionLocal = sessionmaker(
    autocommit=False,  # we manually control when to save changes (commit)
    autoflush=False,   # we manually control when to send changes to DB
    bind=engine        # connect this session factory to our database engine
)

Base = declarative_base()
# Base is the foundation class for all our models
# Every table we define will inherit from this Base

def get_db():
    # This function creates a new database session for each request
    # and automatically closes it when done — preventing memory leaks
    db = SessionLocal()
    try:
        yield db        # yield gives the session to whoever called get_db()
    finally:
        db.close()      # always close the session even if an error occurs