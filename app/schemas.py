from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.utils import NON_DIGITS_RE, PHONE_CHARS_RE


class PlanRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    visits: int | None
    days: int
    price: int


class ClientCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    phone: str = Field(min_length=1, max_length=32)

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        normalized = " ".join(value.split())
        if not normalized:
            raise ValueError("Имя не может быть пустым")
        return normalized

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Телефон не может быть пустым")
        if not PHONE_CHARS_RE.fullmatch(normalized):
            raise ValueError(
                "Телефон должен содержать только цифры и символы +, -, (, )"
            )
        if not 10 <= len(NON_DIGITS_RE.sub("", normalized)) <= 15:
            raise ValueError("Телефон должен содержать от 10 до 15 цифр")
        return normalized


class ClientRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    phone: str


class MembershipCreate(BaseModel):
    plan_id: int


class MembershipRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    plan: PlanRead
    purchased_at: datetime
    expires_at: datetime
    remaining_visits: int | None


class ClientDetail(ClientRead):
    active_membership: MembershipRead | None


class VisitRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    membership_id: int
    visited_at: datetime


class VisitCreated(VisitRead):
    remaining_visits: int | None
