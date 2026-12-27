import pytest
from fastapi.testclient import TestClient

import app

client = TestClient(app.app)


@pytest.mark.parametrize("text,label", [
    ("Are you coming home for dinner tonight?", "ham"),
    ("FREE prize! Call now to claim your cash reward!", "spam"),
])
def test_predictions(text, label):
    response = client.post("/predict", json={"text": text})
    assert response.status_code == 200
    assert response.json() == {"label": label}


@pytest.mark.parametrize("body", [{}, {"text": "  "}, {"text": "x" * 4097}, {"text": 4}])
def test_invalid_messages(body):
    assert client.post("/predict", json=body).status_code == 422


def test_prediction_metrics():
    before = app.requests.labels("success")._value.get()
    client.get("/healthz")
    client.get("/readyz")
    client.post("/predict", json={"text": "Private message for testing"})
    metrics = client.get("/metrics").text
    assert "Private message" not in metrics
    assert "inference_duration_seconds_bucket" in metrics
    assert app.requests.labels("success")._value.get() == before + 1


def test_failure_metric(monkeypatch):
    def fail(*args):
        raise RuntimeError("model failed")

    monkeypatch.setattr(app, "predict", fail)
    with TestClient(app.app, raise_server_exceptions=False) as service:
        assert service.post("/predict", json={"text": "Hello"}).status_code == 500
    assert 'inference_requests_total{status="error"} 1.0' in client.get("/metrics").text
