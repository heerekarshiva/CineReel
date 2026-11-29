"""Server-side daily search limiting.

Counting policy (documented in README):
  * A search is counted when a *valid* identification attempt begins
    (input validated, limit not exceeded) - before the AI is called.
  * Failed or uncertain identifications still count (they cost API money).
  * Invalid/empty/unsupported input is rejected BEFORE consume_search().
  * Retried webhook deliveries carry the same event_id and never count twice.
  * The daily window is the calendar day in Asia/Kolkata.

Atomicity: one INSERT ... ON CONFLICT DO UPDATE ... WHERE search_count < limit
statement. The database serialises concurrent writers on the unique
(user_id, usage_date) row, so parallel requests cannot exceed the limit.
"""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from flask import current_app
from sqlalchemy.exc import IntegrityError

from extensions import db
from models import DailyUsage, User, WebhookEvent


def _insert(model):
    if db.engine.dialect.name == "postgresql":
        from sqlalchemy.dialects.postgresql import insert
    else:  # SQLite is used for local tests only
        from sqlalchemy.dialects.sqlite import insert
    return insert(model)


def _tz() -> ZoneInfo:
    return ZoneInfo(current_app.config["TIMEZONE"])


def local_now(now: datetime | None = None) -> datetime:
    now = now or datetime.now(timezone.utc)
    return now.astimezone(_tz())


def next_reset(now: datetime | None = None) -> datetime:
    n = local_now(now)
    return (n + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)


@dataclass
class UsageResult:
    allowed: bool
    duplicate: bool
    used: int
    limit: int
    resets_at: datetime

    @property
    def remaining(self) -> int:
        return max(self.limit - self.used, 0)


def get_or_create_user(sender_id: str, username: str | None = None) -> User:
    user = User.query.filter_by(instagram_sender_id=sender_id).first()
    if user:
        return user
    try:
        with db.session.begin_nested():
            user = User(instagram_sender_id=sender_id, username=username)
            db.session.add(user)
        db.session.commit()
    except IntegrityError:  # created concurrently by another request
        db.session.rollback()
        user = User.query.filter_by(instagram_sender_id=sender_id).one()
    return user


def daily_limit_for(user: User, now: datetime | None = None) -> int:
    now = now or datetime.now(timezone.utc)
    exp = user.subscription_expires_at
    if exp is not None and exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)
    if user.plan == "pro" and user.subscription_status == "active" and (exp is None or exp > now):
        return current_app.config["PRO_DAILY_LIMIT"]
    return current_app.config["FREE_DAILY_LIMIT"]


def get_usage(user: User, now: datetime | None = None) -> UsageResult:
    today = local_now(now).date()
    row = DailyUsage.query.filter_by(user_id=user.id, usage_date=today).first()
    return UsageResult(True, False, row.search_count if row else 0,
                       daily_limit_for(user, now), next_reset(now))


def consume_search(user: User, event_id: str | None = None,
                   now: datetime | None = None) -> UsageResult:
    """Atomically reserve one search. Never raises on limit; check .allowed."""
    now = now or datetime.now(timezone.utc)
    today = local_now(now).date()
    limit = daily_limit_for(user, now)
    reset = next_reset(now)
    try:
        if event_id:
            ev = _insert(WebhookEvent).values(
                event_id=event_id, event_type="search", status="processing", received_at=now
            ).on_conflict_do_nothing(index_elements=["event_id"])
            if db.session.execute(ev).rowcount == 0:
                db.session.rollback()
                used = get_usage(user, now).used
                return UsageResult(False, True, used, limit, reset)

        stmt = (
            _insert(DailyUsage)
            .values(user_id=user.id, usage_date=today, search_count=1, updated_at=now)
            .on_conflict_do_update(
                index_elements=["user_id", "usage_date"],
                set_={"search_count": DailyUsage.search_count + 1, "updated_at": now},
                where=DailyUsage.search_count < limit,
            )
            .returning(DailyUsage.search_count)
        )
        row = db.session.execute(stmt).first()
        if row is None:  # limit reached: undo the event insert too
            db.session.rollback()
            return UsageResult(False, False, limit, limit, reset)
        db.session.commit()
        return UsageResult(True, False, row[0], limit, reset)
    except Exception:
        db.session.rollback()
        raise


def claim_event(event_id: str, event_type: str, now: datetime | None = None) -> bool:
    """Record an incoming webhook event once. Returns False for replays/retries."""
    now = now or datetime.now(timezone.utc)
    try:
        stmt = _insert(WebhookEvent).values(
            event_id=event_id[:128], event_type=event_type, status="received", received_at=now
        ).on_conflict_do_nothing(index_elements=["event_id"])
        claimed = db.session.execute(stmt).rowcount == 1
        db.session.commit()
        return claimed
    except Exception:
        db.session.rollback()
        raise
