# FinSight AI — Personal Finance Intelligence Platform

A local full-stack personal finance workspace built with React + Vite, FastAPI and SQLite.

## Included features

- Overview dashboard with income, expenses, net cash flow and transaction count.
- Transaction ledger: add, list, search, filter, edit and delete records.
- Transaction types: income, expense, transfer and refund. Transfers are excluded from income/expense totals; refunds remain separately labelled.
- Monthly cash-flow analytics and category-wise expense breakdown.
- Monthly category budgets with actual spending, remaining amount and progress.
- Account labels (cash, savings, current, wallet, card, etc.) and optional transaction-account linking.
- CSV statement import with validation and skipped-row reporting.
- CSV export of transaction records.
- Rule-based finance assistant for questions about recorded income, expenses and net cash flow.
- SQLite persistence; the database is stored at `backend/finsight.db` regardless of the terminal's current directory.
- Vite `/api` proxy to FastAPI to avoid the browser `Failed to fetch` / local CORS-origin mismatch shown in the previous screenshot.

## Requirements

- Python 3.10 or newer
- Node.js 18 or newer (Node 20 LTS recommended)
- npm

## Run on Windows (PowerShell)

Extract the ZIP. Open the extracted `FinSight-AI` folder in VS Code.

### 1. Backend — first terminal

```powershell
cd backend
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
python -m app.init_db
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

If PowerShell blocks activation, run this once in that terminal and activate again:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

Check the backend at http://127.0.0.1:8000/health and API docs at http://127.0.0.1:8000/docs.

### 2. Frontend — second terminal

```powershell
cd frontend
npm install
npm run dev
```

Open the exact Local URL printed by Vite (normally http://127.0.0.1:5173).

**Keep both terminal windows running.** The backend serves `/api` requests through the Vite proxy. Do not open `App.jsx` directly or use a `file://` URL.

## CSV import format

Required headers (case-insensitive): `Date`, `Description`, `Amount`.
Optional headers: `Type`, `Category`.

Example:

```csv
Date,Description,Amount,Type,Category
2026-12-01,Monthly salary,45000,income,Salary
2026-12-02,Groceries,1250,expense,Food & dining
```

Dates must be `YYYY-MM-DD`. CSV uploads are limited to 5 MB. Always review imported records after upload.

## Data and privacy

This is a local single-workspace development application. It does not connect to banks, initiate payments, or provide investment advice. The assistant is deterministic and only summarizes local records; it is not an LLM integration. Authentication, multi-user isolation, encrypted cloud storage, OCR/PDF statement parsing, automatic bank connections, and production deployment hardening are not included. Do not expose this local app to the public internet or enter real financial credentials. Use synthetic/demo data until authentication and security controls are added.

The SQLite database is created automatically in `backend/finsight.db`. Back it up before replacing the project folder. To reset all records, use the API `DELETE /data` from the local docs page or remove the database while the backend is stopped.

## Troubleshooting

- **API Offline / Failed to fetch:** confirm the backend terminal says `Application startup complete`; open http://127.0.0.1:8000/health. Restart Vite after changing `vite.config.js`.
- **Port 8000 is occupied:** stop the other process or change the Uvicorn port and the Vite proxy target together.
- **PowerShell activation error:** use the execution-policy command above.
- **npm install error:** install Node.js LTS, close/reopen terminal, then run `npm install` again.
