import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent

class Config:

    SECRET_KEY = os.environ.get(
        "SECRET_KEY",
        "change-this-development-secret-key"
    )

    DATABASE_PATH = BASE_DIR / "instance" / "poultrypro.db"

    DEBUG = True

    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"