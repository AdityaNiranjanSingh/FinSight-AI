# FinSight AI — Personal Finance Intelligence Platform

FinSight AI is a multi-user personal finance dashboard built with React, Vite, FastAPI, SQLAlchemy and PostgreSQL (SQLite is supported for local development).

## Features

- Email/password registration, login and logout.
- Argon2 password hashing and short-lived JWT access tokens.
- User-scoped transactions, accounts, budgets, analytics, imports, exports and assistant queries.
- Transaction creation, editing, deletion, filtering and date-range queries.
- Income/expense summaries, monthly cash-flow trends and category breakdowns.
- Monthly category budgets with spending and remaining-limit calculations.
- Recurring-payment and unusually-large-expense indicators.
- A simple historical spending baseline (not a guarantee or financial recommendation).
- CSV import with row validation and CSV export.
- GitHub Actions checks for backend tests and frontend production build.

The assistant currently uses deterministic calculations over the signed-in user's own records. It is not an LLM integration and does not connect to banks, initiate payments or provide investment advice.

## Screenshots

### Dashboard
![FinSight AI dashboard](screenshots/overview.webp)

### Transactions
![FinSight AI transactions](screenshots/transactions.webp)

### Analytics
![FinSight AI analytics](screenshots/analytics.webp)

### Budgets
![FinSight AI budgets](screenshots/budgets.webp)

### Finance Assistant
![FinSight AI finance assistant](screenshots/finance-assistant.webp)

## Repository layout

- `backend/`: FastAPI application, SQLAlchemy models, Alembic migration and tests.
- `frontend/`: React/Vite user interface.
- `screenshots/`: application screenshots used in this README.
- `.github/workflows/ci.yml`: backend test and frontend build workflow.

## Local development

### Backend

From the repository root:

```bash
cd backend
python -m venv .venv
# Windows PowerShell: .\\.venv\\Scripts\\Activate.ps1
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Without `DATABASE_URL`, the backend uses a local SQLite database at `backend/finsight.db`. Apply schema migrations before using an existing database:

```bash
alembic upgrade head
```

### Frontend

In another terminal:

```bash
cd frontend
npm ci
npm run dev
```

Open the local URL printed by Vite. The production frontend uses the configured Render API URL in `frontend/src/App.jsx`.

## Environment variables

| Variable | Purpose |
| --- | --- |
| `DATABASE_URL` | SQLAlchemy database URL. PostgreSQL is recommended for deployment; omit for local SQLite. |
| `JWT_SECRET_KEY` | Required in production. Use a long, randomly generated secret and store it only in the hosting provider's environment settings. |
| `APP_ENV` | Set to `production` in production so startup fails if `JWT_SECRET_KEY` is missing. |
| `ACCESS_TOKEN_MINUTES` | Optional access-token lifetime; defaults to 30 minutes. |

Never commit secrets or real financial information to the repository.

## Database migration and existing records

The ownership migration creates a locked legacy owner and assigns existing account, transaction and budget rows to it. Those records are not automatically exposed to newly registered users. Review and back up the production database before applying any migration. Run `alembic upgrade head` once against the intended database before deploying the new API code.

For a fresh database, the migration creates the application tables. For an existing database, the migration adds ownership fields and preserves the old records under the legacy owner.

## CSV import

Required headers (case-insensitive): `Date`, `Description`, `Amount`.
Optional headers: `Type`, `Category`.

```csv
Date,Description,Amount,Type,Category
2026-12-01,Monthly salary,45000,income,Salary
2026-12-02,Groceries,1250,expense,Food
```

Dates must use `YYYY-MM-DD`. Uploads are limited to 5 MB. Review imported rows after upload.

## Security notes

- All personal-data API routes require a valid bearer token.
- Transaction, account and budget queries are scoped to the authenticated user.
- A user cannot attach a transaction to another user's account.
- Passwords are stored as Argon2 hashes, never as plaintext.
- Use HTTPS in production and keep `JWT_SECRET_KEY` private.
- Use synthetic data during development and testing.
- Do not enter bank passwords, card PINs or other banking credentials.

The current assistant is a basic data-summary feature, not a substitute for professional financial guidance.
