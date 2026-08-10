"""Demo-seed sanity checks for the closed beta (Phase 6).

These are pure unit tests: no PostgreSQL/Redis needed. They guard the demo
dataset against the classic closed-beta bug of **future-dated** transactions
(which would sort above newly added transactions and inflate "today" stats),
and pin the demo realism rules (real password only in code, past created_at,
current-month dates capped at today).
"""

from datetime import datetime, timedelta
from random import Random

from scripts.seed_demo import _rand_date


def _start_of_month(dt: datetime) -> datetime:
    return dt.replace(day=1, hour=0, minute=0, second=0, microsecond=0)


def test_current_month_seed_date_capped_at_today():
    # months_back == 0 stays inside the current month and never lands on a
    # future DATE (the seed intentionally picks 9am-6pm hours for realism, so
    # only the date part is compared).
    now = datetime.now()
    for seed in range(50):
        d = _rand_date(Random(seed), 0)
        assert d.date() <= now.date(), f"future-dated seed row: {d} > {now}"
        assert _start_of_month(d) == _start_of_month(now), f"{d} is not in the current month"


def test_historical_seed_dates_are_in_the_past():
    # 1..6 months back must resolve to the right shifted month, always in the past.
    now = datetime.now()
    for months_back in range(1, 7):
        for seed in range(50):
            d = _rand_date(Random(seed), months_back)
            assert d < now, f"future-dated seed row: {d} >= {now}"
            # Expected year/month for the shifted month (handles year boundary).
            idx = now.month - 1 - months_back
            exp_year = now.year + idx // 12
            exp_month = idx % 12 + 1
            assert d.year == exp_year and d.month == exp_month, f"{d} for {months_back=}"


def test_seed_docstring_warns_about_future_dates():
    # The invariant is documented at the source so future editors keep the cap.
    import inspect

    from scripts import seed_demo

    doc = inspect.getdoc(seed_demo._rand_date)
    assert doc is not None
    assert "never generates future-dated" in doc
    assert "capped at today" in doc


def test_demo_users_created_at_is_in_the_past():
    # Demo users are created 180..900 days ago, so they never look "just joined"
    # and never skew "today's predictions" style monitoring for closed beta.
    src = _read_seed_source()
    assert "timedelta(days=rng.randint(180, 900))" in src


def test_demo_password_is_constant_and_not_blank():
    from scripts import seed_demo

    assert seed_demo.DEMO_PASSWORD == "Demo1234!"
    assert len(seed_demo.DEMO_PASSWORD) >= 8


def _read_seed_source() -> str:
    from pathlib import Path

    return (Path(__file__).resolve().parent.parent / "scripts" / "seed_demo.py").read_text(
        encoding="utf-8"
    )
