import os
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent


class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY", "dev-change-me-before-production")
    SQLALCHEMY_DATABASE_URI = os.environ.get(
        "DATABASE_URL", f"sqlite:///{BASE_DIR / 'drugverify.db'}"
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    ADMIN_EMAIL = os.environ.get("ADMIN_EMAIL", "admin@drugverify.local")
    ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "Admin123!")

    # --- Anti-cloning controls -------------------------------------------------
    # Every physical unit in a batch is serialised with its own single-use QR
    # code, so a genuine unit is verified exactly once. This caps how many units
    # one batch may declare (and therefore how many QR codes are generated).
    MAX_BATCH_QUANTITY = int(os.environ.get("MAX_BATCH_QUANTITY", "1000"))
    # Base URL embedded in generated QR codes when no request context is active
    # (e.g. startup backfill). In a request, the live external URL is used.
    BASE_URL = os.environ.get("BASE_URL", "http://127.0.0.1:5000")
    # Best-effort IP geolocation lookup. Disabled by default so the app never
    # blocks on the network; set GEO_LOOKUP=1 to enable the external lookup.
    GEO_LOOKUP = os.environ.get("GEO_LOOKUP", "0") == "1"
    GEO_LOOKUP_URL = os.environ.get("GEO_LOOKUP_URL", "http://ip-api.com/json/{ip}?fields=country")
    GEO_LOOKUP_TIMEOUT = float(os.environ.get("GEO_LOOKUP_TIMEOUT", "2"))

