"""Local authenticated API smoke test: run from backend with `python -m tests.smoke_test`."""
from uuid import uuid4

from fastapi.testclient import TestClient
from app.main import app


with TestClient(app) as client:
    assert client.get("/health").status_code == 200

    email = f"smoke-{uuid4().hex}@example.com"
    registered = client.post("/auth/register", json={
        "name": "Smoke Test",
        "email": email,
        "password": "StrongSmokePassword123",
    })
    assert registered.status_code == 201, registered.text
    token = registered.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    created = client.post("/transactions", headers=headers, json={
        "description": "Test salary",
        "category": "Salary",
        "amount": 12000,
        "direction": "income",
        "transaction_date": "2026-12-01",
    })
    assert created.status_code == 201, created.text
    tx_id = created.json()["id"]

    summary = client.get("/analytics/summary", headers=headers)
    assert summary.status_code == 200, summary.text
    assert float(summary.json()["income"]) == 12000.0

    updated = client.patch(
        f"/transactions/{tx_id}",
        headers=headers,
        json={"amount": 12500},
    )
    assert updated.status_code == 200, updated.text

    deleted = client.delete(f"/transactions/{tx_id}", headers=headers)
    assert deleted.status_code == 204, deleted.text

print("FinSight AI authenticated API smoke test passed.")
