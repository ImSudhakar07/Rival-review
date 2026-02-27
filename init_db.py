# init_db.py
# This is a one-time setup script that creates all our database tables
# Run this once before starting the app for the first time

from database import engine, Base
# engine → our database connection
# Base   → the foundation class that knows about all our models

import models
# importing models registers all our table classes with Base
# without this import, Base wouldn't know about Project, App, Review etc.

def init_database():
    print("Creating database tables...")
    Base.metadata.create_all(bind=engine)
    # create_all → looks at all classes that inherit from Base
    # and creates their corresponding tables in SQLite if they don't exist
    # it's safe to run multiple times — it won't recreate existing tables
    print("Database tables created successfully!")

if __name__ == "__main__":
    # this block only runs when you execute this file directly
    # it won't run if this file is imported by another file
    init_database()