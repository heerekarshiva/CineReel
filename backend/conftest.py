import pytest

from app import create_app
from extensions import db


class TestConfig:
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    TESTING = True
    TIMEZONE = "Asia/Kolkata"
    FREE_DAILY_LIMIT = 2
    PRO_DAILY_LIMIT = 50
    ADMIN_API_KEY = "test-admin"
    FRONTEND_URL = "http://localhost:5173"
    MAX_CONTENT_LENGTH = 12 * 1024 * 1024
    MAX_IMAGES_PER_REQUEST = 4
    MAX_IMAGE_BYTES = 8 * 1024 * 1024
    RATELIMIT_ENABLED = False
    RATELIMIT_STORAGE_URI = "memory://"
    META_APP_SECRET = "app-secret"
    WEBHOOK_VERIFY_TOKEN = "verify-me"
    META_ACCESS_TOKEN = "tok"
    INSTAGRAM_ACCOUNT_ID = "999"
    META_GRAPH_VERSION = "v23.0"
    META_GRAPH_BASE = ""
    AI_PROVIDER, AI_API_KEY, AI_MODEL, TMDB_API_KEY = "anthropic", "", "", ""


@pytest.fixture()
def app():
    app = create_app(TestConfig)
    with app.app_context():
        db.drop_all()
        db.create_all()
        yield app
        db.session.remove()


@pytest.fixture()
def client(app):
    return app.test_client()
