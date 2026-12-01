from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Client, Plan, Visit
from app.schemas import (
    ClientCreate,
    ClientDetail,
    ClientRead,
    MembershipCreate,
    MembershipRead,
    PlanRead,
    VisitCreated,
    VisitRead,
)
from app.services import (
    get_active_membership,
    get_client_or_404,
    record_visit,
    sell_membership,
)
from app.utils import normalize_phone, phone_digits

router = APIRouter()


@router.get("/plans", response_model=list[PlanRead])
def list_plans(db: Session = Depends(get_db)) -> list[Plan]:
    return list(db.scalars(select(Plan).order_by(Plan.id)).all())


@router.get("/clients", response_model=list[ClientRead])
def search_clients(
    phone: str | None = Query(default=None, min_length=3, max_length=32),
    db: Session = Depends(get_db),
) -> list[Client]:
    """Bonus: find clients by full or partial phone number."""
    statement = select(Client).order_by(Client.id)

    if phone is not None:
        digits = phone_digits(phone)
        if not digits:
            return []
        search_fragment = digits[-10:] if len(digits) >= 10 else digits
        statement = statement.where(
            Client.phone_normalized.contains(search_fragment)
        )

    return list(db.scalars(statement).all())


@router.post(
    "/clients",
    response_model=ClientRead,
    status_code=status.HTTP_201_CREATED,
)
def create_client(
    payload: ClientCreate,
    db: Session = Depends(get_db),
) -> Client:
    normalized_phone = normalize_phone(payload.phone)
    existing_id = db.scalar(
        select(Client.id).where(Client.phone_normalized == normalized_phone)
    )
    if existing_id is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Клиент с таким телефоном уже существует",
        )

    client = Client(
        name=payload.name,
        phone=payload.phone,
        phone_normalized=normalized_phone,
    )
    db.add(client)
    try:
        db.commit()
    except IntegrityError:
        # Covers the race when two requests create the same phone at once.
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Клиент с таким телефоном уже существует",
        ) from None

    db.refresh(client)
    return client


@router.get("/clients/{client_id}", response_model=ClientDetail)
def get_client(client_id: int, db: Session = Depends(get_db)) -> ClientDetail:
    client = get_client_or_404(db, client_id)
    membership = get_active_membership(db, client.id)
    return ClientDetail(
        id=client.id,
        name=client.name,
        phone=client.phone,
        active_membership=(
            MembershipRead.model_validate(membership)
            if membership is not None
            else None
        ),
    )


@router.post(
    "/clients/{client_id}/memberships",
    response_model=MembershipRead,
    status_code=status.HTTP_201_CREATED,
)
def create_membership(
    client_id: int,
    payload: MembershipCreate,
    db: Session = Depends(get_db),
) -> MembershipRead:
    client = get_client_or_404(db, client_id)
    plan = db.get(Plan, payload.plan_id)
    if plan is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Тариф не найден",
        )

    membership = sell_membership(db, client, plan)
    return MembershipRead.model_validate(membership)


@router.post(
    "/clients/{client_id}/visits",
    response_model=VisitCreated,
    status_code=status.HTTP_201_CREATED,
)
def create_visit(
    client_id: int,
    db: Session = Depends(get_db),
) -> VisitCreated:
    client = get_client_or_404(db, client_id)
    visit, remaining_visits = record_visit(db, client)
    return VisitCreated(
        id=visit.id,
        membership_id=visit.membership_id,
        visited_at=visit.visited_at,
        remaining_visits=remaining_visits,
    )


@router.get("/clients/{client_id}/visits", response_model=list[VisitRead])
def list_visits(client_id: int, db: Session = Depends(get_db)) -> list[Visit]:
    get_client_or_404(db, client_id)
    statement = (
        select(Visit)
        .where(Visit.client_id == client_id)
        .order_by(Visit.visited_at.desc(), Visit.id.desc())
    )
    return list(db.scalars(statement).all())
