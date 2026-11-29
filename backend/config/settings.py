import os

from dotenv import load_dotenv

load_dotenv()


def _db_url() -> str:
    url = os.getenv("DATABASE_URL", "sqlite:///cinereel_dev.db")
    # Use the psycopg (v3) driver for Postgres URLs such as Neon's.
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
    if url.startswith("postgresql://"):
        url = "postgresql+psycopg://" + url[len("postgresql://"):]
    return url


class Config:
    SQLALCHEMY_DATABASE_URI = _db_url()
    SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True}
    MAX_CONTENT_LENGTH = 12 * 1024 * 1024  # hard cap on request body (12 MB)

    FRONTEND_URL = os.getenv("FRONTEND_URL", "http://localhost:5173")
    ADMIN_API_KEY = os.getenv("ADMIN_API_KEY", "")

    TIMEZONE = "Asia/Kolkata"
    FREE_DAILY_LIMIT = int(os.getenv("FREE_DAILY_LIMIT", "2"))
    PRO_DAILY_LIMIT = int(os.getenv("PRO_DAILY_LIMIT", "50"))

    TMDB_API_KEY = os.getenv("TMDB_API_KEY", "")
    AI_PROVIDER = os.getenv("AI_PROVIDER", "anthropic")
    AI_API_KEY = os.getenv("AI_API_KEY", "")
    AI_MODEL = os.getenv("AI_MODEL", "")

    MAX_IMAGES_PER_REQUEST = 4
    MAX_IMAGE_BYTES = 8 * 1024 * 1024
    RATELIMIT_STORAGE_URI = os.getenv("RATELIMIT_STORAGE_URI", "memory://")

    META_APP_SECRET = os.getenv("META_APP_SECRET", "")
    META_ACCESS_TOKEN = os.getenv("META_ACCESS_TOKEN", "")
    INSTAGRAM_ACCOUNT_ID = os.getenv("INSTAGRAM_ACCOUNT_ID", "")
    WEBHOOK_VERIFY_TOKEN = os.getenv("WEBHOOK_VERIFY_TOKEN", "")
    META_GRAPH_VERSION = os.getenv("META_GRAPH_VERSION", "v23.0")
    META_GRAPH_BASE = os.getenv("META_GRAPH_BASE", "")  # auto-detected from token if empty
