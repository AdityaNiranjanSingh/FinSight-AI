"""Local API smoke test: run from backend with `python -m tests.smoke_test`."""
from fastapi.testclient import TestClient
from app.main import app

with TestClient(app) as client:
    assert client.get('/health').status_code == 200
    created = client.post('/transactions', json={
        'description': 'Test salary', 'category': 'Salary', 'amount': 12000,
        'direction': 'income', 'transaction_date': '2026-12-01'
    })
    assert created.status_code == 201, created.text
    tx_id = created.json()['id']
    assert client.get('/analytics/summary').json()['income'] == '12000.00'
    assert client.patch(f'/transactions/{tx_id}', json={'amount': 12500}).status_code == 200
    assert client.delete(f'/transactions/{tx_id}').status_code == 204
print('FinSight AI API smoke test passed.')
