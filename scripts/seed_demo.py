"""Seed a rich demo dataset so the platform is immediately usable.

Creates ~18 users with varied financial profiles, 6 months of transactions for
each, recalculates rule-engine credit scores, and promotes one demo admin.
Every seeded account shares the password:  Demo1234!

Usage:
    $env:PYTHONPATH='.'; python scripts/seed_demo.py
"""

import sys

from datetime import date, datetime, timedelta
from decimal import Decimal
from random import Random

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.security import hash_password
from app.core.config import settings
from app.db.database import SessionLocal, engine, Base
from app.models.transaction import Transaction
from app.models.user import User
from app.services.credit_score_service import recalculate

DEMO_PASSWORD = "Demo1234!"

# (first, last, employment, monthly_income_uzs, spending_style)
# spending_style drives the savings rate -> risk band variety.
PROFILES = [
    ("Aziz", "Karimov", "employed", 8_000_000, "disciplined"),
    ("Dilnoza", "Rahimova", "employed", 6_500_000, "disciplined"),
    ("Jasur", "Toshpulatov", "employed", 12_000_000, "average"),
    ("Madina", "Yusupova", "employed", 9_000_000, "average"),
    ("Sherzod", "Aliyev", "self_employed", 15_000_000, "disciplined"),
    ("Gulnora", "Saidova", "self_employed", 10_000_000, "average"),
    ("Bekzod", "Umarov", "employed", 4_500_000, "risky"),
    ("Nilufar", "Nazarova", "student", 1_500_000, "average"),
    ("Otabek", "Ismoilov", "unemployed", 0, "risky"),
    ("Feruza", "Qodirova", "employed", 7_000_000, "disciplined"),
    ("Rustam", "Mirzaev", "retired", 5_000_000, "disciplined"),
    ("Sevara", "Ergasheva", "employed", 11_000_000, "average"),
    ("Timur", "Norbekov", "self_employed", 20_000_000, "risky"),
    ("Kamola", "Xolmatova", "employed", 3_500_000, "average"),
    ("Davron", "Rasulov", "employed", 13_500_000, "disciplined"),
    ("Zarina", "Abdullaeva", "student", 2_000_000, "average"),
    ("Ulugbek", "Yuldashev", "unemployed", 0, "risky"),
    ("Shahnoza", "Ganiyeva", "employed", 9_500_000, "average"),
    ("Erkin", "Sultanov", "retired", 4_000_000, "average"),
]

# Legacy category labels (category_id stays NULL in the seed data).
_SPENDING_RATIO = {"disciplined": 0.55, "average": 0.85, "risky": 1.25}
_EMPLOYMENT_BASE_AGE = {
    "employed": (24, 55),
    "self_employed": (26, 60),
    "student": (18, 26),
    "unemployed": (20, 45),
    "retired": (58, 70),
}

_EXPENSE_SHARES = {
    "rent": 0.32,
    "utilities": 0.10,
    "food": 0.25,
    "transport": 0.13,
    "shopping": 0.20,
}


def _rand_date(rng: Random, months_back: int) -> datetime:
    """A random timestamp within the month ``months_back`` months ago.

    The current month (``months_back == 0``) is capped at today so the seed
    never generates future-dated transactions — those would sort above newly
    added transactions and make the "newest first" list look scrambled.
    """
    now = datetime.now()
    index = now.month - 1 - months_back
    year = now.year + index // 12
    month = index % 12 + 1
    last_day = now.day if months_back == 0 else 28
    day = rng.randint(1, last_day)
    return datetime(year, month, day, rng.randint(9, 18), rng.randint(0, 59))


def _seed_transactions(db: Session, user: User, style: str, income: int, rng: Random) -> None:
    """Six months of realistic income/expense history for one user."""
    ratio = _SPENDING_RATIO[style]
    for months_back in range(5, -1, -1):
        if income > 0:
            # Main salary, ~90-105% of declared, paid around the 1st-5th.
            salary = income * rng.uniform(0.9, 1.05)
            db.add(
                Transaction(
                    user_id=user.id,
                    transaction_date=_rand_date(rng, months_back),
                    amount=Decimal(str(round(salary, -2))),
                    transaction_type="income",
                    currency="UZS",
                    merchant_name="Salary",
                    category="salary",
                    description="Monthly salary",
                    source="manual",
                )
            )
            if rng.random() < 0.6:
                db.add(
                    Transaction(
                        user_id=user.id,
                        transaction_date=_rand_date(rng, months_back),
                        amount=Decimal(str(rng.randint(1, 3) * 200_000)),
                        transaction_type="income",
                        currency="UZS",
                        merchant_name="Bonus",
                        category="bonus",
                        description="Performance bonus",
                        source="manual",
                    )
                )
        budget = income * ratio if income > 0 else rng.randint(1_200_000, 2_500_000)
        for label, share in _EXPENSE_SHARES.items():
            amount = budget * share * rng.uniform(0.8, 1.25)
            db.add(
                Transaction(
                    user_id=user.id,
                    transaction_date=_rand_date(rng, months_back),
                    amount=Decimal(str(round(amount, -2))),
                    transaction_type="expense",
                    currency="UZS",
                    merchant_name=label.capitalize(),
                    category=label,
                    description=f"Monthly {label}",
                    source="manual",
                )
            )


def ensure_seed_allowed(app_env: str, demo_mode: bool, force: bool) -> None:
    """Refuse to seed demo accounts in public-launch deployments.

    Demo accounts share a public password (``Demo1234!``) and one of them is an
    admin, so they must never exist in a public-launch environment. Blocked when
    ``APP_ENV=production`` OR ``DEMO_MODE=false``. Raise SystemExit unless the
    operator explicitly passes ``--force``.
    """
    if app_env == "production" and not force:
        raise SystemExit(
            "Refusing to seed demo accounts with APP_ENV=production.\n"
            "Demo accounts share a public password and include an admin.\n"
            "If you really need them (staging only), re-run with --force."
        )
    if not demo_mode and not force:
        raise SystemExit(
            "Refusing to seed demo accounts with DEMO_MODE=false.\n"
            "Demo accounts share a public password and include an admin.\n"
            "If you really need them, re-run with --force."
        )


def main() -> None:
    ensure_seed_allowed(settings.APP_ENV, settings.DEMO_MODE, "--force" in sys.argv)
    Base.metadata.create_all(engine)
    db: Session = SessionLocal()
    try:
        existing = set(db.scalars(select(User.email)).all())
        admin_user: User | None = None
        rng = Random(2026)
        created = 0
        for index, (first, last, employment, income, style) in enumerate(PROFILES):
            email = f"{first.lower()}.{last.lower()}@demo.uz"
            if email in existing:
                continue
            age_lo, age_hi = _EMPLOYMENT_BASE_AGE[employment]
            birth_year = datetime.now().year - rng.randint(age_lo, age_hi)
            user = User(
                first_name=first,
                last_name=last,
                email=email,
                phone=f"+99890{rng.randint(100_00_00, 999_99_99):07d}",
                birth_date=date(birth_year, rng.randint(1, 12), rng.randint(1, 28)),
                passport_number=f"AC{rng.randint(1000000, 9999999)}",
                monthly_income=income,
                employment_status=employment,
                hashed_password=hash_password(DEMO_PASSWORD),
                role="admin" if index == 0 else "user",
                is_active=True,
                is_email_verified=True,
                created_at=datetime.now() - timedelta(days=rng.randint(180, 900)),
            )
            db.add(user)
            db.flush()
            _seed_transactions(db, user, style, income, rng)
            if index == 0:
                admin_user = user
            created += 1
            existing.add(email)

        db.commit()

        # Recalculate rule-engine scores so the ML trainer sees both risk classes.
        if admin_user is not None:
            admin_user.role = "admin"
            db.add(admin_user)
        bands: dict[str, int] = {}
        for user in db.scalars(select(User).where(User.email.like("%@demo.uz"))).all():
            snapshot = recalculate(db, user)
            db.add(snapshot)
            bands[snapshot.risk_level] = bands.get(snapshot.risk_level, 0) + 1
        db.commit()

        print(f"Seeded {created} new demo users (admin: {admin_user.email if admin_user else 'none'}).")
        print(f"Risk bands after scoring: {bands}")
        print(f"All demo users share the password: {DEMO_PASSWORD}")
    finally:
        db.close()


if __name__ == "__main__":
    main()

