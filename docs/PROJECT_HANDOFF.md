# FinSight AI — Project Handoff

## Architecture

```mermaid
flowchart LR
    U[User] -->|HTTPS| V[React + Vite frontend]
    V -->|Bearer JWT| A[FastAPI API]
    A --> AU[Authentication and authorization]
    AU --> DB[(PostgreSQL)]
    A --> TX[Transactions and accounts]
    A --> AN[Analytics and insights]
    A --> BG[Budgets]
    A --> CS[CSV import and export]
    A --> AI[Rule-based finance assistant]
    TX --> DB
    AN --> DB
    BG --> DB
    CS --> DB
    AI --> DB
```

## Main request flow

1. A user registers or signs in through the React application.
2. FastAPI verifies the password hash and issues a short-lived JWT.
3. The frontend sends the token in the Authorization header.
4. The API resolves the token to a user and scopes personal-data queries to that user ID.
5. SQLAlchemy reads or writes the user's records in the configured database.
6. Analytics and assistant responses are calculated from that user's records only.

## Technology

- Frontend: React, Vite, JavaScript and CSS.
- Backend: Python, FastAPI and Pydantic.
- Persistence: SQLAlchemy with PostgreSQL in deployment and SQLite for local development.
- Authentication: Argon2 password hashing and JWT bearer tokens.
- Quality checks: pytest and GitHub Actions; Vite production build.

## Screenshot checklist

Capture fresh screenshots from a test account after the feature branch is deployed to a safe staging environment:

- [ ] Sign-up screen.
- [ ] Login screen.
- [ ] Main dashboard with sample income and expenses.
- [ ] Transaction list with date/category filters.
- [ ] Add and edit transaction flow.
- [ ] Account list and account form.
- [ ] Monthly budget with spent and remaining amounts.
- [ ] Monthly trend and category analytics.
- [ ] Insights and assistant answer.
- [ ] CSV import result and CSV export.
- [ ] Mobile-width dashboard.

Use synthetic sample data only. Do not include real names, account numbers, balances, email addresses, tokens, or other personal information in portfolio screenshots.

## LinkedIn project description

**FinSight AI | Multi-user Personal Finance Intelligence Platform**

Built a full-stack personal finance dashboard using React, FastAPI, SQLAlchemy and PostgreSQL. The application includes user authentication, isolated personal records, transaction management, accounts, monthly budgets, spending analytics, CSV import/export and a rule-based finance assistant.

Implemented password hashing with Argon2, JWT-based API authentication, user-scoped database queries, and automated backend/frontend checks with GitHub Actions.

**Tech stack:** React, Vite, Python, FastAPI, SQLAlchemy, PostgreSQL, SQLite, JWT, Argon2, pytest, GitHub Actions.

The assistant currently provides deterministic summaries from recorded transactions; it is not an LLM-powered financial advisor and does not connect to banks or initiate payments.

## Release checklist

- [ ] Confirm all GitHub Actions checks pass on the final commit.
- [ ] Review the ownership migration against a backup of the intended database.
- [ ] Set a strong JWT_SECRET_KEY and APP_ENV=production in the hosting environment.
- [ ] Confirm DATABASE_URL points to the intended PostgreSQL database.
- [ ] Apply Alembic migrations before starting the new API version.
- [ ] Verify the configured CORS origin matches the deployed frontend.
- [ ] Smoke-test registration, login, CRUD, analytics, CSV and cross-user isolation in staging.
- [ ] Confirm no secrets or real financial records are committed.
- [ ] Only then approve production deployment.
