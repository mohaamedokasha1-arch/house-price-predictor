"""
tests/test_prediction.py
========================
Unit tests for the House Price Prediction API (Phase 3):

1. POST /predict with a VALID payload  -> 200 + a sane predicted price.
2. POST /predict with an INVALID payload -> 422 (Pydantic validation).

The FastAPI `lifespan` runs inside the TestClient context manager, so the
model pipeline is loaded from `models/house_price.pkl` for real.

Run from the `backend/` directory:

    pytest -v
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.main import app

VALID_PAYLOAD = {
    "location": "Whitefield",
    "size": "2 BHK",
    "furnishingstatus": "Semi-Furnished",
    "total_sqft": 1200.0,
    "carpet_area_sqm": 92.9,          # -> converted to ~1000 sqft
    "floor": "2 out of 5",
    "bathrooms": 2,
    "balcony": 1,
    "car_parking": 1,
}


@pytest.fixture(scope="module")
def client() -> TestClient:
    """TestClient with the app lifespan (model loading) active."""
    with TestClient(app) as test_client:
        yield test_client


def test_health_endpoint(client: TestClient) -> None:
    """The readiness probe should report a healthy, loaded model."""
    response = client.get("/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "healthy"
    assert body["model_loaded"] is True
    assert body["model"] in {"Random Forest", "Linear Regression"}


def test_cors_preflight_allows_deployed_frontend(client: TestClient) -> None:
    """A browser hosted on an HTTPS deployment can call the public API."""
    response = client.options(
        "/predict",
        headers={
            "Origin": "https://example.vercel.app",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        },
    )
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "*"
    assert "POST" in response.headers["access-control-allow-methods"]


def test_predict_get_is_method_not_allowed(client: TestClient) -> None:
    """The form must POST. A GET /predict is the classic 405."""
    response = client.get("/predict")
    assert response.status_code == 405
    assert "POST" in response.headers.get("allow", "")


def test_predict_trailing_slash_still_accepts_post(client: TestClient) -> None:
    """Proxies that add a trailing slash must not turn this into a 405."""
    response = client.post("/predict/", json=VALID_PAYLOAD)
    assert response.status_code == 200
    assert response.json()["predicted_price"] > 0


def test_predict_valid_payload_returns_price(client: TestClient) -> None:
    """A valid request must return 200 with a positive predicted price."""
    response = client.post("/predict", json=VALID_PAYLOAD)
    assert response.status_code == 200

    body = response.json()
    assert "predicted_price" in body
    assert isinstance(body["predicted_price"], float)
    assert body["predicted_price"] > 0
    assert body["currency"] == "INR"
    assert body["formatted_price"].startswith("₹")
    assert body["request_id"]
    assert body["model"] in {"Random Forest", "Linear Regression"}

    # Sanity: a 1200 sqft 2BHK in Whitefield should be worth crores/lacs, not ₹12
    assert body["predicted_price"] > 500_000
    assert body["predicted_price"] < 50_000_000


def test_predict_unknown_location_falls_back_to_other(client: TestClient) -> None:
    """Locations outside the top-50 are bucketed to 'other' — still 200."""
    payload = dict(VALID_PAYLOAD)
    payload["location"] = "Nowhereville"     # not in top-50 -> 'other'
    response = client.post("/predict", json=payload)
    assert response.status_code == 200
    assert response.json()["predicted_price"] > 0


def test_predict_invalid_payload_returns_422(client: TestClient) -> None:
    """Missing required fields / wrong types must be rejected with 422."""
    # (a) missing location entirely
    payload = dict(VALID_PAYLOAD)
    del payload["location"]
    response = client.post("/predict", json=payload)
    assert response.status_code == 422

    # (b) negative / zero total_sqft
    payload = dict(VALID_PAYLOAD)
    payload["total_sqft"] = -150
    response = client.post("/predict", json=payload)
    assert response.status_code == 422

    # (c) garbage furnishing status
    payload = dict(VALID_PAYLOAD)
    payload["furnishingstatus"] = "Golden Plated"
    response = client.post("/predict", json=payload)
    assert response.status_code == 422

    # (d) wrong type for bathrooms
    payload = dict(VALID_PAYLOAD)
    payload["bathrooms"] = "two"
    response = client.post("/predict", json=payload)
    assert response.status_code == 422

    # (e) blank floor string
    payload = dict(VALID_PAYLOAD)
    payload["floor"] = "   "
    response = client.post("/predict", json=payload)
    assert response.status_code == 422

    # FastAPI/Pydantic responses carry a machine-readable error list
    error_body = response.json()
    assert "detail" in error_body
