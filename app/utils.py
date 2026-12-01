from __future__ import annotations

import re
from datetime import datetime, timezone

PHONE_CHARS_RE = re.compile(r"^\+?[0-9\s()\-]+$")
NON_DIGITS_RE = re.compile(r"\D")


def utcnow() -> datetime:
    """Return the current time as a timezone-aware UTC datetime."""
    return datetime.now(timezone.utc)


def normalize_phone(phone: str) -> str:
    """Build a canonical phone representation used for duplicate checks.

    The original phone is kept for display. This value only makes equivalent
    Russian numbers such as ``8 (999) 123-45-67`` and ``+7 999 123 45 67``
    compare as the same phone.
    """
    value = phone.strip()
    digits = NON_DIGITS_RE.sub("", value)

    if value.startswith("+"):
        return f"+{digits}"
    if len(digits) == 11 and digits.startswith(("7", "8")):
        return f"+7{digits[1:]}"
    if len(digits) == 10:
        return f"+7{digits}"
    return digits


def phone_digits(phone: str) -> str:
    return NON_DIGITS_RE.sub("", phone)
