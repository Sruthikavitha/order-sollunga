import pytest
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
    assert response.json()["selected_transcript"] == "rendu parotta kaaram kammi"


def test_parse_endpoint_selects_alternative_with_more_recognized_dishes():
    with TestClient(app) as client:
        response = client.post(
            "/api/parse",
            json={
                "transcript": "ஒரு பரோட்டா",
                "alternatives": ["ரெண்டு பரோட்டா ஒரு தோசை"],
            },
        )

    assert response.status_code == 200
    result = response.json()
    assert result["selected_transcript"] == "ரெண்டு பரோட்டா ஒரு தோசை"
    assert [(item["dish_id"], item["quantity"]) for item in result["items"]] == [
        ("parotta", 2),
        ("dosai", 1),
    ]


def test_parse_endpoint_uses_higher_match_score_when_dish_counts_tie():
    with TestClient(app) as client:
        response = client.post(
            "/api/parse",
            json={"transcript": "porot", "alternatives": ["porotta"]},
        )

    assert response.status_code == 200
    result = response.json()
    assert result["selected_transcript"] == "porotta"
    assert result["match_score"] == 100


def test_parse_endpoint_requires_a_transcript():
    with TestClient(app) as client:
        response = client.post("/api/parse", json={})

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"
    assert response.json()["error"]["message"] == "Request validation failed."
    assert response.json()["error"]["details"][0]["location"] == ["body", "transcript"]


@pytest.mark.parametrize(
    ("path", "limit"),
    [
        ("/api/parse", 64 * 1024),
        ("/api/orders", 1024 * 1024),
        ("/api/asr", 26 * 1024 * 1024),
    ],
)
def test_api_endpoints_reject_oversized_request_bodies(path, limit):
    with TestClient(app) as client:
        response = client.post(
            path,
            content=b"",
            headers={
                "content-length": str(limit + 1),
                "content-type": "application/json",
            },
        )

    assert response.status_code == 413
    assert response.json() == {
        "error": {
            "code": "request_too_large",
            "message": "Request body exceeds the allowed size.",
        }
    }


def test_request_validation_rejects_unexpected_body_fields():
    with TestClient(app) as client:
        response = client.post("/api/parse", json={"transcript": "tea", "debug": True})

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


def test_unknown_routes_use_the_standard_error_response():
    with TestClient(app) as client:
        response = client.get("/api/missing")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "http_error"


def test_api_body_limits_cover_streamed_bodies_without_content_length():
    oversized_body = b"x" * (64 * 1024 + 1)
    with TestClient(app) as client:
        response = client.post(
            "/api/parse",
            content=oversized_body,
            headers={"content-length": "0", "content-type": "application/json"},
        )

    assert response.status_code == 413
    assert response.json()["error"]["code"] == "http_error"
