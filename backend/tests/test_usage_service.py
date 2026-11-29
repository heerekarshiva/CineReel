from datetime import datetime, timedelta, timezone

from services import usage_service as us


def ist(y, m, d, h, mi=0):
    """Build a UTC datetime from an IST wall-clock time."""
    return datetime(y, m, d, h, mi, tzinfo=timezone.utc) - timedelta(hours=5, minutes=30)


def test_exactly_two_free_searches(app):
    u = us.get_or_create_user("u1")
    t = ist(2026, 1, 10, 10)
    assert us.consume_search(u, now=t).allowed
    assert us.consume_search(u, now=t).allowed
    r = us.consume_search(u, now=t)
    assert not r.allowed and r.used == 2 and r.remaining == 0


def test_resets_at_indian_midnight_not_utc(app):
    u = us.get_or_create_user("u2")
    for _ in range(2):
        us.consume_search(u, now=ist(2026, 1, 10, 23, 50))
    assert not us.consume_search(u, now=ist(2026, 1, 10, 23, 59)).allowed
    # 00:05 IST next day is 18:35 UTC on the SAME UTC day -> must still be a fresh quota
    assert us.consume_search(u, now=ist(2026, 1, 11, 0, 5)).allowed


def test_duplicate_event_not_double_counted(app):
    u = us.get_or_create_user("u3")
    t = ist(2026, 1, 10, 9)
    assert us.consume_search(u, "evt-1", now=t).allowed
    dup = us.consume_search(u, "evt-1", now=t)
    assert dup.duplicate and not dup.allowed
    assert us.get_usage(u, t).used == 1


def test_limit_hit_does_not_burn_event_id(app):
    u = us.get_or_create_user("u4")
    t = ist(2026, 1, 10, 9)
    us.consume_search(u, "a", now=t)
    us.consume_search(u, "b", now=t)
    assert not us.consume_search(u, "c", now=t).allowed
    assert us.consume_search(u, "c", now=ist(2026, 1, 11, 9)).allowed


def test_pro_plan_gets_higher_limit(app):
    u = us.get_or_create_user("u5")
    u.plan, u.subscription_status = "pro", "active"
    assert us.daily_limit_for(u) == 50


def test_users_are_independent(app):
    a, b = us.get_or_create_user("a"), us.get_or_create_user("b")
    t = ist(2026, 1, 10, 9)
    us.consume_search(a, now=t)
    us.consume_search(a, now=t)
    assert us.consume_search(b, now=t).allowed
