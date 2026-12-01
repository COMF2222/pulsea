from __future__ import annotations

from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, Index, Integer, String
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from app.types import UTCDateTime
from app.utils import utcnow


class Base(DeclarativeBase):
    pass


class Plan(Base):
    __tablename__ = "plans"
    __table_args__ = (
        CheckConstraint(
            "visits IS NULL OR visits > 0",
            name="ck_plans_visits_positive",
        ),
        CheckConstraint("days > 0", name="ck_plans_days_positive"),
        CheckConstraint("price >= 0", name="ck_plans_price_non_negative"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False, unique=True)
    visits: Mapped[int | None] = mapped_column(Integer, nullable=True)
    days: Mapped[int] = mapped_column(Integer, nullable=False)
    price: Mapped[int] = mapped_column(Integer, nullable=False)

    memberships: Mapped[list[Membership]] = relationship(back_populates="plan")


class Client(Base):
    __tablename__ = "clients"
    __table_args__ = (
        CheckConstraint("length(trim(name)) > 0", name="ck_clients_name_not_empty"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    phone: Mapped[str] = mapped_column(String(32), nullable=False)
    phone_normalized: Mapped[str] = mapped_column(
        String(32), nullable=False, unique=True, index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), nullable=False, default=utcnow
    )

    memberships: Mapped[list[Membership]] = relationship(
        back_populates="client",
        cascade="all, delete-orphan",
        order_by="Membership.id",
    )
    visits: Mapped[list[Visit]] = relationship(
        back_populates="client",
        cascade="all, delete-orphan",
        order_by="Visit.id",
    )


class Membership(Base):
    __tablename__ = "memberships"
    __table_args__ = (
        CheckConstraint(
            "remaining_visits IS NULL OR remaining_visits >= 0",
            name="ck_memberships_remaining_non_negative",
        ),
        CheckConstraint(
            "expires_at > purchased_at",
            name="ck_memberships_valid_period",
        ),
        Index("ix_memberships_client_expires", "client_id", "expires_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    client_id: Mapped[int] = mapped_column(
        ForeignKey("clients.id", ondelete="CASCADE"), nullable=False, index=True
    )
    plan_id: Mapped[int] = mapped_column(
        ForeignKey("plans.id"), nullable=False, index=True
    )
    purchased_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), nullable=False, default=utcnow
    )
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    remaining_visits: Mapped[int | None] = mapped_column(Integer, nullable=True)

    client: Mapped[Client] = relationship(back_populates="memberships")
    plan: Mapped[Plan] = relationship(back_populates="memberships", lazy="joined")
    visits: Mapped[list[Visit]] = relationship(
        back_populates="membership",
        cascade="all, delete-orphan",
        order_by="Visit.id",
    )


class Visit(Base):
    __tablename__ = "visits"
    __table_args__ = (
        Index("ix_visits_client_visited", "client_id", "visited_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    client_id: Mapped[int] = mapped_column(
        ForeignKey("clients.id", ondelete="CASCADE"), nullable=False, index=True
    )
    membership_id: Mapped[int] = mapped_column(
        ForeignKey("memberships.id", ondelete="CASCADE"), nullable=False, index=True
    )
    visited_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), nullable=False, default=utcnow, index=True
    )

    client: Mapped[Client] = relationship(back_populates="visits")
    membership: Mapped[Membership] = relationship(back_populates="visits")
