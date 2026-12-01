from __future__ import annotations

from datetime import datetime, timedelta

from fastapi import HTTPException, status
from sqlalchemy import or_, select, update
from sqlalchemy.orm import Session

from app.models import Client, Membership, Plan, Visit
from app.utils import utcnow

NO_ACTIVE_MEMBERSHIP = "Нет активного абонемента"
ACTIVE_MEMBERSHIP_EXISTS = "У клиента уже есть активный абонемент"


def get_client_or_404(db: Session, client_id: int) -> Client:
    client = db.get(Client, client_id)
    if client is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Клиент не найден",
        )
    return client


def get_active_membership(
    db: Session,
    client_id: int,
    *,
    at: datetime | None = None,
) -> Membership | None:
    """Return the client's active membership, if there is one.

    A membership is active when it has not expired and either has remaining
    visits or is unlimited (``remaining_visits is NULL``).
    """
    now = at or utcnow()
    statement = (
        select(Membership)
        .where(
            Membership.client_id == client_id,
            Membership.expires_at > now,
            or_(
                Membership.remaining_visits.is_(None),
                Membership.remaining_visits > 0,
            ),
        )
        .order_by(Membership.purchased_at.desc(), Membership.id.desc())
        .limit(1)
    )
    return db.scalar(statement)


def sell_membership(
    db: Session,
    client: Client,
    plan: Plan,
    *,
    at: datetime | None = None,
) -> Membership:
    now = at or utcnow()
    if get_active_membership(db, client.id, at=now) is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=ACTIVE_MEMBERSHIP_EXISTS,
        )

    membership = Membership(
        client_id=client.id,
        plan_id=plan.id,
        purchased_at=now,
        expires_at=now + timedelta(days=plan.days),
        remaining_visits=plan.visits,
    )
    db.add(membership)
    db.commit()
    db.refresh(membership)
    return membership


def record_visit(
    db: Session,
    client: Client,
    *,
    at: datetime | None = None,
) -> tuple[Visit, int | None]:
    now = at or utcnow()
    membership = get_active_membership(db, client.id, at=now)
    if membership is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=NO_ACTIVE_MEMBERSHIP,
        )

    if membership.remaining_visits is not None:
        # The conditional UPDATE makes the visit limit safe against two
        # simultaneous requests trying to spend the last remaining visit.
        result = db.execute(
            update(Membership)
            .where(
                Membership.id == membership.id,
                Membership.expires_at > now,
                Membership.remaining_visits.is_not(None),
                Membership.remaining_visits > 0,
            )
            .values(remaining_visits=Membership.remaining_visits - 1)
            .execution_options(synchronize_session=False)
        )
        if result.rowcount != 1:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=NO_ACTIVE_MEMBERSHIP,
            )
        db.refresh(membership)

    visit = Visit(
        client_id=client.id,
        membership_id=membership.id,
        visited_at=now,
    )
    db.add(visit)
    db.commit()
    db.refresh(visit)
    return visit, membership.remaining_visits
