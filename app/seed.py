from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Plan

PLAN_SEEDS: tuple[dict[str, int | str | None], ...] = (
    {"id": 1, "name": "Разовое", "visits": 1, "days": 7, "price": 1000},
    {"id": 2, "name": "8 занятий", "visits": 8, "days": 30, "price": 6000},
    {"id": 3, "name": "Безлимит", "visits": None, "days": 30, "price": 9000},
)


def seed_plans(db: Session) -> None:
    """Create the required plans if they do not exist yet (idempotent)."""
    existing_ids = set(db.scalars(select(Plan.id)).all())
    for plan_data in PLAN_SEEDS:
        if plan_data["id"] not in existing_ids:
            db.add(Plan(**plan_data))
    db.commit()
