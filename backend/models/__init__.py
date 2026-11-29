from datetime import datetime, timezone

from sqlalchemy import UniqueConstraint

from extensions import db


def _now():
    return datetime.now(timezone.utc)


class User(db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    instagram_sender_id = db.Column(db.String(64), unique=True, nullable=False, index=True)
    username = db.Column(db.String(64))
    created_at = db.Column(db.DateTime(timezone=True), default=_now, nullable=False)
    subscription_status = db.Column(db.String(16), default="none", nullable=False)  # none|active|expired
    plan = db.Column(db.String(16), default="free", nullable=False)  # free|pro
    subscription_expires_at = db.Column(db.DateTime(timezone=True))


class DailyUsage(db.Model):
    __tablename__ = "daily_usage"
    __table_args__ = (UniqueConstraint("user_id", "usage_date", name="uq_usage_user_date"),)

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    usage_date = db.Column(db.Date, nullable=False)  # calendar date in Asia/Kolkata
    search_count = db.Column(db.Integer, default=0, nullable=False)
    updated_at = db.Column(db.DateTime(timezone=True), default=_now, nullable=False)


class SearchHistory(db.Model):
    __tablename__ = "search_history"
    __table_args__ = (db.Index("ix_search_user_created", "user_id", "created_at"),)

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    input_type = db.Column(db.String(16), nullable=False)  # image|video|text|link
    input_reference = db.Column(db.String(255))  # hash/ID only, never raw media
    movie_title = db.Column(db.String(255))
    tmdb_movie_id = db.Column(db.Integer)
    poster_path = db.Column(db.String(255))
    confidence = db.Column(db.Float)
    status = db.Column(db.String(16), nullable=False)  # identified|uncertain|error
    created_at = db.Column(db.DateTime(timezone=True), default=_now, nullable=False)


class WebhookEvent(db.Model):
    __tablename__ = "webhook_events"

    id = db.Column(db.Integer, primary_key=True)
    event_id = db.Column(db.String(128), unique=True, nullable=False)
    event_type = db.Column(db.String(32), nullable=False)
    status = db.Column(db.String(16), default="received", nullable=False)
    received_at = db.Column(db.DateTime(timezone=True), default=_now, nullable=False)
