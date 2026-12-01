from __future__ import annotations

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.models import Membership
from app.utils import utcnow


def create_client(
    api_client: TestClient,
    *,
    name: str = "Иван Иванов",
    phone: str = "+7 (999) 123-45-67",
) -> dict:
    response = api_client.post("/clients", json={"name": name, "phone": phone})
    assert response.status_code == 201, response.text
    return response.json()


def buy_membership(api_client: TestClient, client_id: int, plan_id: int) -> dict:
    response = api_client.post(
        f"/clients/{client_id}/memberships",
        json={"plan_id": plan_id},
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_plans_are_seeded_on_startup(api_client: TestClient) -> None:
    response = api_client.get("/plans")

    assert response.status_code == 200
    plans = response.json()
    assert [(plan["id"], plan["name"]) for plan in plans] == [
        (1, "Разовое"),
        (2, "8 занятий"),
        (3, "Безлимит"),
    ]
    assert plans[0] == {
        "id": 1,
        "name": "Разовое",
        "visits": 1,
        "days": 7,
        "price": 1000,
    }
    assert plans[2]["visits"] is None


def test_create_and_read_client(api_client: TestClient) -> None:
    created = create_client(api_client)

    assert created["name"] == "Иван Иванов"
    assert created["phone"] == "+7 (999) 123-45-67"

    response = api_client.get(f"/clients/{created['id']}")
    assert response.status_code == 200
    assert response.json() == {
        "id": created["id"],
        "name": "Иван Иванов",
        "phone": "+7 (999) 123-45-67",
        "active_membership": None,
    }


def test_duplicate_phone_returns_409(api_client: TestClient) -> None:
    create_client(api_client)

    response = api_client.post(
        "/clients",
        json={"name": "Другой клиент", "phone": "+7 (999) 123-45-67"},
    )

    assert response.status_code == 409


def test_equivalent_phone_formats_are_treated_as_duplicate(
    api_client: TestClient,
) -> None:
    create_client(api_client, phone="8 (999) 123-45-67")

    response = api_client.post(
        "/clients",
        json={"name": "Другой клиент", "phone": "+7 999 123 45 67"},
    )

    assert response.status_code == 409


@pytest.mark.parametrize(
    "payload",
    [
        {"name": "", "phone": "+7 (999) 123-45-67"},
        {"name": "   ", "phone": "+7 (999) 123-45-67"},
        {"name": "Иван", "phone": "not-a-phone"},
        {"name": "Иван", "phone": "12345"},
        {"name": "Иван", "phone": ""},
        {"phone": "+7 (999) 123-45-67"},
    ],
)
def test_invalid_client_payload_returns_422(
    api_client: TestClient, payload: dict
) -> None:
    response = api_client.post("/clients", json=payload)
    assert response.status_code == 422


def test_second_active_membership_returns_409(api_client: TestClient) -> None:
    client = create_client(api_client)
    buy_membership(api_client, client["id"], plan_id=2)

    response = api_client.post(
        f"/clients/{client['id']}/memberships",
        json={"plan_id": 3},
    )

    assert response.status_code == 409
    assert response.json()["detail"] == "У клиента уже есть активный абонемент"


def test_visit_spends_visits_and_then_returns_400(api_client: TestClient) -> None:
    client = create_client(api_client)
    buy_membership(api_client, client["id"], plan_id=2)

    first_visit = api_client.post(f"/clients/{client['id']}/visits")
    assert first_visit.status_code == 201
    assert first_visit.json()["remaining_visits"] == 7

    for expected_remaining in range(6, -1, -1):
        response = api_client.post(f"/clients/{client['id']}/visits")
        assert response.status_code == 201
        assert response.json()["remaining_visits"] == expected_remaining

    exhausted = api_client.post(f"/clients/{client['id']}/visits")
    assert exhausted.status_code == 400
    assert exhausted.json()["detail"] == "Нет активного абонемента"

    detail = api_client.get(f"/clients/{client['id']}").json()
    assert detail["active_membership"] is None
    assert len(api_client.get(f"/clients/{client['id']}/visits").json()) == 8


def test_unlimited_membership_does_not_spend_visits(
    api_client: TestClient,
) -> None:
    client = create_client(api_client)
    membership = buy_membership(api_client, client["id"], plan_id=3)
    assert membership["remaining_visits"] is None

    for _ in range(3):
        response = api_client.post(f"/clients/{client['id']}/visits")
        assert response.status_code == 201
        assert response.json()["remaining_visits"] is None

    detail = api_client.get(f"/clients/{client['id']}").json()
    assert detail["active_membership"] is not None
    assert detail["active_membership"]["remaining_visits"] is None
    assert len(api_client.get(f"/clients/{client['id']}/visits").json()) == 3


def test_visit_history_is_newest_first(api_client: TestClient) -> None:
    client = create_client(api_client)
    buy_membership(api_client, client["id"], plan_id=3)

    first = api_client.post(f"/clients/{client['id']}/visits").json()
    second = api_client.post(f"/clients/{client['id']}/visits").json()

    response = api_client.get(f"/clients/{client['id']}/visits")
    assert response.status_code == 200
    assert [visit["id"] for visit in response.json()] == [
        second["id"],
        first["id"],
    ]


def test_expired_membership_is_not_active_and_can_be_replaced(
    api_client: TestClient,
    session_factory: sessionmaker[Session],
) -> None:
    client = create_client(api_client)
    membership = buy_membership(api_client, client["id"], plan_id=1)

    with session_factory() as db:
        stored = db.get(Membership, membership["id"])
        assert stored is not None
        stored.purchased_at = utcnow() - timedelta(days=2)
        stored.expires_at = utcnow() - timedelta(days=1)
        db.commit()

    detail = api_client.get(f"/clients/{client['id']}").json()
    assert detail["active_membership"] is None

    visit = api_client.post(f"/clients/{client['id']}/visits")
    assert visit.status_code == 400

    replacement = api_client.post(
        f"/clients/{client['id']}/memberships",
        json={"plan_id": 2},
    )
    assert replacement.status_code == 201


def test_used_up_membership_can_be_replaced(api_client: TestClient) -> None:
    client = create_client(api_client)
    buy_membership(api_client, client["id"], plan_id=1)

    assert api_client.post(f"/clients/{client['id']}/visits").status_code == 201
    assert api_client.post(f"/clients/{client['id']}/visits").status_code == 400

    response = api_client.post(
        f"/clients/{client['id']}/memberships",
        json={"plan_id": 2},
    )
    assert response.status_code == 201


def test_missing_resources_return_404(api_client: TestClient) -> None:
    client = create_client(api_client)

    assert api_client.get("/clients/9999").status_code == 404
    assert api_client.get("/clients/9999/visits").status_code == 404
    assert api_client.post("/clients/9999/visits").status_code == 404
    assert (
        api_client.post(
            "/clients/9999/memberships",
            json={"plan_id": 1},
        ).status_code
        == 404
    )
    assert (
        api_client.post(
            f"/clients/{client['id']}/memberships",
            json={"plan_id": 9999},
        ).status_code
        == 404
    )


def test_search_clients_by_phone(api_client: TestClient) -> None:
    first = create_client(
        api_client, name="Первый", phone="8 (999) 111-22-33"
    )
    create_client(api_client, name="Второй", phone="+7 (999) 444-55-66")

    exact = api_client.get("/clients", params={"phone": "+7 999 111-22-33"})
    assert exact.status_code == 200
    assert [client["id"] for client in exact.json()] == [first["id"]]

    partial = api_client.get("/clients", params={"phone": "44455"})
    assert partial.status_code == 200
    assert [client["name"] for client in partial.json()] == ["Второй"]

    all_clients = api_client.get("/clients")
    assert all_clients.status_code == 200
    assert len(all_clients.json()) == 2
