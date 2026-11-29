from fastapi.testclient import TestClient

from main import app


def test_table_route_serves_customer_voice_screen():
    with TestClient(app) as client:
        response = client.get("/table/7")

    assert response.status_code == 200
    assert "customer.html" not in response.text
    assert 'id="mic-button"' in response.text
    assert "window.location.pathname.match" in response.text


def test_parse_endpoint_returns_parse_order_result():
    with TestClient(app) as client:
        response = client.post(
            "/api/parse",
            json={"transcript": "rendu parotta kaaram kammi"},
        )

    assert response.status_code == 200
    assert response.json()["items"] == [
        {
            "dish_id": "parotta",
            "dish": "Parotta",
            "quantity": 2,
            "changes": ["less spicy"],
        }
    ]


def test_parse_endpoint_requires_a_transcript():
    with TestClient(app) as client:
        response = client.post("/api/parse", json={})

    assert response.status_code == 422
