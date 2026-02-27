# config.py
# This file loads all environment variables from .env in one central place
# Instead of calling os.getenv() everywhere in the code, we import from here
# This makes it easy to update configuration in one place

import os
from dotenv import load_dotenv

load_dotenv()
# reads the .env file and loads all variables into the environment

GROK_API_KEY = os.getenv("GROK_API_KEY")
# the xAI API key — used in every Grok API call

GROK_MODEL = os.getenv("GROK_MODEL", "grok-beta")
# the exact model string for xAI API
# IMPORTANT: verify this from https://docs.x.ai before making API calls
# we store it here so we only need to update it in .env — not hunt through code

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./rivalreview.db")
# path to our SQLite database file
# sqlite:///./rivalreview.db means:
# sqlite://  → use SQLite
# /./        → in the current directory
# rivalreview.db → file named rivalreview.db