import os
from datetime import date
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

os.environ.setdefault("APP_ENV", "test")

from app.core.database import Base, get_db
from app.main import app


@pytest.fixture()
def client():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(dbapi_connection, _):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    Base.metadata.create_all(bind=engine)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=engine)
    engine.dispose()


def register(client, email):
    response = client.post("/auth/register", json={
        "name": email.split("@")[0],
        "email": email,
        "password": "StrongTestPassword123",
    })
    assert response.status_code == 201, response.text
    return response.json()["access_token"]


def auth(token):
    return {"Authorization": f"Bearer {token}"}


def transaction_payload(description="Test expense", amount="125.00"):
    return {
        "description": description,
        "category": "Food",
        "amount": amount,
        "direction": "expense",
        "transaction_date": date.today().isoformat(),
    }


def test_private_routes_require_authentication(client):
    response = client.get("/transactions")
    assert response.status_code == 401


def test_users_cannot_read_or_modify_each_others_transactions(client):
    alice = register(client, "alice@example.com")
    bob = register(client, "bob@example.com")

    created = client.post("/transactions", json=transaction_payload("Alice lunch"), headers=auth(alice))
    assert created.status_code == 201, created.text
    transaction_id = created.json()["id"]

    bob_list = client.get("/transactions", headers=auth(bob))
    assert bob_list.status_code == 200
    assert bob_list.json() == []

    assert client.patch(
        f"/transactions/{transaction_id}",
        json={"description": "Changed by Bob"},
        headers=auth(bob),
    ).status_code == 404
    assert client.delete(f"/transactions/{transaction_id}", headers=auth(bob)).status_code == 404

    alice_list = client.get("/transactions", headers=auth(alice))
    assert [row["description"] for row in alice_list.json()] == ["Alice lunch"]


def test_accounts_and_budgets_are_user_scoped(client):
    alice = register(client, "alice2@example.com")
    bob = register(client, "bob2@example.com")

    account = client.post("/accounts", json={"name": "Alice bank"}, headers=auth(alice))
    assert account.status_code == 201, account.text
    account_id = account.json()["id"]

    cross_link = client.post(
        "/transactions",
        json={**transaction_payload(), "account_id": account_id},
        headers=auth(bob),
    )
    assert cross_link.status_code == 404

    budget = client.post(
        "/budgets",
        json={"category": "Food", "month": date.today().strftime("%Y-%m"), "limit_amount": "500.00"},
        headers=auth(alice),
    )
    assert budget.status_code == 201, budget.text
    assert client.get("/budgets", headers=auth(bob)).json() == []
    assert client.get("/accounts", headers=auth(bob)).json() == []


def test_login_and_current_user(client):
    token = register(client, "login@example.com")
    response = client.post("/auth/login", json={
        "email": "login@example.com",
        "password": "StrongTestPassword123",
    })
    assert response.status_code == 200
    assert client.get("/auth/me", headers=auth(token)).json()["email"] == "login@example.com"
    assert client.post("/auth/login", json={
        "email": "login@example.com",
        "password": "incorrect-password",
    }).status_code == 401


def test_csv_import_and_clear_data_only_affect_current_user(client):
    alice = register(client, "csv-alice@example.com")
    bob = register(client, "csv-bob@example.com")

    csv_content = (
        "Date,Description,Amount,Type,Category\\n"
        "2026-12-01,Part-time work,2500,income,Work\\n"
        "2026-12-02,Groceries,450,expense,Food\\n"
    )
    imported = client.post(
        "/imports/csv",
        files={"file": ("transactions.csv", csv_content, "text/csv")},
        headers=auth(alice),
    )
    assert imported.status_code == 200, imported.text
    assert imported.json()["imported"] == 2

    assert len(client.get("/transactions", headers=auth(alice)).json()) == 2
    assert client.get("/transactions", headers=auth(bob)).json() == []

    cleared = client.delete("/data", headers=auth(alice))
    assert cleared.status_code == 200
    assert client.get("/transactions", headers=auth(alice)).json() == []
    assert client.get("/transactions", headers=auth(bob)).json() == []
