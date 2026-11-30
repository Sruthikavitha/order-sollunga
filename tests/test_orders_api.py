import pytest
from fastapi.testclient import TestClient

import main


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "DATA_DIR", tmp_path)
    monkeypatch.setattr(main, "DATABASE_PATH", tmp_path / "order_sollunga.db")
    with TestClient(main.app) as test_client:
        yield test_client


def order_payload(table, started_at):
    return {
        "table": table,
        "started_at": started_at,
        "items": [
            {"dish": "Parotta", "quantity": 2, "changes": ["less spicy"]},
            {"dish": "Dosai", "quantity": 1, "changes": []},
        ],
    }


def test_create_order_persists_items_and_lists_newest_first(client):
    first = client.post(
        "/api/orders",
        json=order_payload(2, "2026-11-30T00:00:00+05:30"),
    )
    second = client.post(
        "/api/orders",
        json=order_payload(4, "2026-11-30T00:01:00+05:30"),
    )

    assert first.status_code == 200
    assert second.status_code == 200
    saved = first.json()
    assert saved["table"] == 2
    assert saved["status"] == "new"
    assert saved["confirmed_at"]
    assert saved["items"] == [
        {"dish": "Parotta", "quantity": 2, "changes": ["less spicy"]},
        {"dish": "Dosai", "quantity": 1, "changes": []},
    ]

    listed = client.get("/api/orders?status=new")
    assert listed.status_code == 200
    assert [ticket["id"] for ticket in listed.json()] == [
        second.json()["id"],
        saved["id"],
    ]


def test_order_bill_waiter_and_done_events_are_broadcast(client):
    with (
        client.websocket_connect("/ws") as first,
        client.websocket_connect("/ws") as second,
    ):
        created = client.post(
            "/api/orders",
            json=order_payload(7, "2026-11-30T00:00:00Z"),
        ).json()
        assert first.receive_json() == {"type": "order", **created}
        assert second.receive_json() == {"type": "order", **created}

        assert client.post("/api/bill", json={"table": 7}).json() == {
            "type": "bill",
            "table": 7,
        }
        assert first.receive_json() == {"type": "bill", "table": 7}
        assert second.receive_json() == {"type": "bill", "table": 7}

        assert client.post("/api/waiter", json={"table": 7}).json() == {
            "type": "waiter",
            "table": 7,
        }
        assert first.receive_json() == {"type": "waiter", "table": 7}
        assert second.receive_json() == {"type": "waiter", "table": 7}

        done = client.post(f"/api/orders/{created['id']}/done")
        assert done.status_code == 200
        assert done.json()["status"] == "done"
        done_event = {
            "type": "order_done",
            "id": created["id"],
            "table": 7,
            "status": "done",
        }
        assert first.receive_json() == done_event
        assert second.receive_json() == done_event

    assert client.get("/api/orders?status=new").json() == []
    assert len(client.get("/api/orders?status=done").json()) == 1


def test_order_endpoints_validate_and_report_missing_ids(client):
    invalid = client.post(
        "/api/orders",
        json={
            "table": 1,
            "started_at": "2026-11-30T00:00:00Z",
            "items": [{"dish": "Parotta", "quantity": 0}],
        },
    )
    assert invalid.status_code == 422
    assert client.post("/api/orders/999/done").status_code == 404


def test_table_actions_require_a_table_number(client):
    assert client.post("/api/bill", json={}).status_code == 422
    assert client.post("/api/waiter", json={"table": 0}).status_code == 422


def test_table_actions_reject_unexpected_body_fields(client):
    response = client.post("/api/bill", json={"table": 7, "unexpected": True})

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


def test_kitchen_route_serves_kitchen_screen(client):
    response = client.get("/kitchen")

    assert response.status_code == 200
    assert "Kitchen tickets" in response.text
    assert "/api/orders?status=new" in response.text
