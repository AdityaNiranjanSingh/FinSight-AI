
from datetime import date
from decimal import Decimal
from typing import Optional
from collections import defaultdict
import csv
import io

from fastapi import FastAPI, Depends, HTTPException, Query, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.core.database import Base, engine, SessionLocal
from app.core.auth import get_current_user
from app.core.security import hash_password, verify_password, create_access_token
from app.models import User, Transaction, Account, Budget
from app.schemas import (
    TransactionCreate,
    TransactionUpdate,
    TransactionOut,
    SummaryOut,
    AccountIn,
    AccountOut,
    BudgetIn,
    BudgetOut,
    RegisterIn,
    LoginIn,
    TokenOut,
    UserOut,
)


app = FastAPI(
    title="FinSight AI",
    description="Personal Finance Intelligence Platform",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:5174",
        "http://127.0.0.1:5174",
        "https://finsight-ai-web-lovat.vercel.app"
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def startup():
    Base.metadata.create_all(bind=engine)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def tx_query(db, owner_id, start_date=None, end_date=None):
    q = db.query(Transaction).filter(Transaction.owner_id == current_user.id, Transaction.owner_id == owner_id)

    if start_date:
        q = q.filter(Transaction.transaction_date >= start_date)

    if end_date:
        q = q.filter(Transaction.transaction_date <= end_date)

    return q


def get_month_range(month: str):
    """Convert YYYY-MM into the first day of this month and the next month."""
    try:
        year, month_number = map(int, month.split("-"))

        if len(month) != 7 or month[4] != "-":
            raise ValueError

        month_start = date(year, month_number, 1)

        if month_number == 12:
            next_month = date(year + 1, 1, 1)
        else:
            next_month = date(year, month_number + 1, 1)

        return month_start, next_month

    except (ValueError, TypeError):
        raise HTTPException(
            status_code=400,
            detail="Month must be in YYYY-MM format",
        )


# ---------------- AUTHENTICATION ----------------

@app.post("/auth/register", response_model=TokenOut, status_code=201)
def register(payload: RegisterIn, db: Session = Depends(get_db)):
    email = payload.email.strip().lower()
    existing = db.query(User).filter(User.email == email).first()
    if existing:
        raise HTTPException(status_code=409, detail="An account with this email already exists")
    user = User(
        name=payload.name.strip(),
        email=email,
        hashed_password=hash_password(payload.password),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    token = create_access_token(str(user.id))
    return TokenOut(access_token=token, user=UserOut(id=user.id, name=user.name, email=user.email))


@app.post("/auth/login", response_model=TokenOut)
def login(payload: LoginIn, db: Session = Depends(get_db)):
    email = payload.email.strip().lower()
    user = db.query(User).filter(User.email == email).first()
    if user is None or not verify_password(payload.password, user.hashed_password):
        raise HTTPException(
            status_code=401,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    token = create_access_token(str(user.id))
    return TokenOut(access_token=token, user=UserOut(id=user.id, name=user.name, email=user.email))


@app.get("/auth/me", response_model=UserOut)
def current_user_profile(current_user: User = Depends(get_current_user)):
    return UserOut(id=current_user.id, name=current_user.name, email=current_user.email)


@app.get("/")
def home():
    return {
        "message": "Welcome to FinSight AI",
        "status": "healthy",
        "version": "1.0.0",
    }


@app.get("/health")
def health():
    return {
        "status": "healthy",
        "database": engine.dialect.name,
    }


# ---------------- TRANSACTIONS ----------------

@app.get("/transactions", response_model=list[TransactionOut])
def list_transactions(
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    direction: Optional[str] = Query(
        None,
        pattern="^(income|expense|transfer|refund)$",
    ),
    category: Optional[str] = None,
    account_id: Optional[int] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    q = tx_query(db, current_user.id, start_date, end_date)

    if direction:
        q = q.filter(Transaction.direction == direction)

    if category:
        q = q.filter(Transaction.category == category)

    if account_id:
        q = q.filter(Transaction.account_id == account_id, Transaction.owner_id == current_user.id)

    return q.order_by(
        Transaction.transaction_date.desc(),
        Transaction.id.desc(),
    ).all()


@app.post(
    "/transactions",
    response_model=TransactionOut,
    status_code=201,
)
def create_transaction(
    payload: TransactionCreate,
    db: Session = Depends(get_db),
):
    if payload.account_id and not db.query(Account).filter(Account.owner_id == current_user.id, 
        Account.id == payload.account_id
    ).first():
        raise HTTPException(404, "Account not found")

    item = Transaction(**payload.model_dump(), owner_id=current_user.id)
    db.add(item)
    db.commit()
    db.refresh(item)

    return item


@app.patch(
    "/transactions/{transaction_id}",
    response_model=TransactionOut,
)
def update_transaction(
    transaction_id: int,
    payload: TransactionUpdate,
    db: Session = Depends(get_db),
):
    item = db.query(Transaction).filter(
        Transaction.id == transaction_id
    ).first()

    if not item:
        raise HTTPException(404, "Transaction not found")

    data = payload.model_dump(exclude_unset=True)

    if data.get("account_id") and not db.query(Account).filter(
        Account.id == data["account_id"]
    ).first():
        raise HTTPException(404, "Account not found")

    for key, value in data.items():
        setattr(item, key, value)

    db.commit()
    db.refresh(item)

    return item


@app.delete(
    "/transactions/{transaction_id}",
    status_code=204,
)
def delete_transaction(
    transaction_id: int,
    db: Session = Depends(get_db),
):
    item = db.query(Transaction).filter(
        Transaction.id == transaction_id
    ).first()

    if not item:
        raise HTTPException(404, "Transaction not found")

    db.delete(item)
    db.commit()


# ---------------- ANALYTICS ----------------

@app.get("/analytics/summary", response_model=SummaryOut)
def summary(
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    db: Session = Depends(get_db),
):
    rows = tx_query(db, start_date, end_date).all()

    inc = sum(
        (r.amount for r in rows if r.direction == "income"),
        Decimal("0.00"),
    )

    exp = sum(
        (r.amount for r in rows if r.direction == "expense"),
        Decimal("0.00"),
    )

    net = inc - exp

    return SummaryOut(
        income=inc,
        expenses=exp,
        net_cash_flow=net,
        balance=net,
        transaction_count=len(rows),
    )


@app.get("/analytics/categories")
def category_analytics(
    month: Optional[str] = None,
    db: Session = Depends(get_db),
):
    q = db.query(Transaction).filter(
        Transaction.direction == "expense"
    )

    if month:
        month_start, next_month = get_month_range(month)

        q = q.filter(
            Transaction.transaction_date >= month_start,
            Transaction.transaction_date < next_month,
        )

    rows = q.all()
    totals = defaultdict(Decimal)

    for row in rows:
        totals[row.category] += row.amount

    return [
        {"category": key, "total": value}
        for key, value in sorted(
            totals.items(),
            key=lambda item: item[1],
            reverse=True,
        )
    ]


@app.get("/analytics/monthly")
def monthly_analytics(db: Session = Depends(get_db)):
    rows = db.query(Transaction).filter(Transaction.owner_id == current_user.id).all()

    buckets = defaultdict(
        lambda: {
            "income": Decimal("0.00"),
            "expenses": Decimal("0.00"),
        }
    )

    for row in rows:
        key = row.transaction_date.strftime("%Y-%m")

        if row.direction == "income":
            buckets[key]["income"] += row.amount

        elif row.direction == "expense":
            buckets[key]["expenses"] += row.amount

    return [
        {
            "month": key,
            "income": value["income"],
            "expenses": value["expenses"],
            "net": value["income"] - value["expenses"],
        }
        for key, value in sorted(buckets.items())
    ]


# ---------------- INSIGHTS ----------------

@app.get("/insights/recurring")
def recurring_insights(db: Session = Depends(get_db)):
    groups = defaultdict(list)

    rows = (
        db.query(Transaction).filter(Transaction.owner_id == current_user.id)
        .filter(Transaction.direction == "expense")
        .order_by(Transaction.transaction_date)
        .all()
    )

    for row in rows:
        key = " ".join(row.description.lower().split())
        groups[key].append(row)

    result = []

    for key, items in groups.items():
        if len(items) >= 2:
            amounts = [float(item.amount) for item in items]
            avg = sum(amounts) / len(amounts)

            result.append({
                "description": items[-1].description,
                "occurrences": len(items),
                "average_amount": round(avg, 2),
                "last_date": items[-1].transaction_date.isoformat(),
                "confidence": "medium" if len(items) < 3 else "high",
            })

    return sorted(
        result,
        key=lambda item: item["occurrences"],
        reverse=True,
    )


@app.get("/insights/anomalies")
def anomaly_insights(db: Session = Depends(get_db)):
    rows = (
        db.query(Transaction)
        .filter(Transaction.direction == "expense")
        .all()
    )

    if len(rows) < 3:
        return []

    values = [float(row.amount) for row in rows]
    avg = sum(values) / len(values)

    return [
        {
            "id": row.id,
            "description": row.description,
            "amount": row.amount,
            "date": row.transaction_date.isoformat(),
            "message": (
                "This expense is notably higher than your average "
                "recorded expense. Please review."
            ),
        }
        for row in rows
        if float(row.amount) > max(avg * 2.5, avg + 1000)
    ]


@app.get("/insights/forecast")
def forecast_insight(db: Session = Depends(get_db)):
    data = monthly_analytics(db, current_user)
    recent = data[-3:]

    if not recent:
        return {
            "available": False,
            "message": (
                "Add transactions across one or more months "
                "to build a simple baseline."
            ),
        }

    vals = [float(item["expenses"]) for item in recent]

    return {
        "available": True,
        "estimated_next_month_expenses": round(
            sum(vals) / len(vals), 2
        ),
        "based_on_months": len(vals),
        "method": (
            "Simple average of the latest three available "
            "calendar months"
        ),
        "disclaimer": (
            "A rough historical baseline, not a guarantee "
            "or financial recommendation."
        ),
    }


# ---------------- ACCOUNTS ----------------

@app.get("/accounts", response_model=list[AccountOut])
def accounts(db: Session = Depends(get_db)):
    return db.query(Account).filter(Account.owner_id == current_user.id).order_by(Account.name).all()


@app.post(
    "/accounts",
    response_model=AccountOut,
    status_code=201,
)
def add_account(
    payload: AccountIn,
    db: Session = Depends(get_db),
):
    item = Account(**payload.model_dump(), owner_id=current_user.id)
    db.add(item)
    db.commit()
    db.refresh(item)

    return item


@app.patch(
    "/accounts/{account_id}",
    response_model=AccountOut,
)
def edit_account(
    account_id: int,
    payload: AccountIn,
    db: Session = Depends(get_db),
):
    item = db.query(Account).filter(
        Account.id == account_id
    ).first()

    if not item:
        raise HTTPException(404, "Account not found")

    for key, value in payload.model_dump().items():
        setattr(item, key, value)

    db.commit()
    db.refresh(item)

    return item


@app.delete("/accounts/{account_id}", status_code=204)
def remove_account(
    account_id: int,
    db: Session = Depends(get_db),
):
    item = db.query(Account).filter(
        Account.id == account_id
    ).first()

    if not item:
        raise HTTPException(404, "Account not found")

    db.query(Transaction).filter(
        Transaction.account_id == account_id
    ).update({Transaction.account_id: None})

    db.delete(item)
    db.commit()


# ---------------- BUDGETS ----------------

@app.get("/budgets")
def list_budgets(
    month: Optional[str] = None,
    db: Session = Depends(get_db),
):
    q = db.query(Budget).filter(Budget.owner_id == current_user.id, Budget.owner_id == current_user.id)

    if month:
        get_month_range(month)
        q = q.filter(Budget.month == month)

    result = []

    for budget in q.order_by(
        Budget.month.desc(),
        Budget.category,
    ).all():

        month_start, next_month = get_month_range(budget.month)

        spent = (
            db.query(Transaction.amount)
            .filter(
                Transaction.owner_id == current_user.id,
                Transaction.category == budget.category,
                Transaction.direction == "expense",
                Transaction.transaction_date >= month_start,
                Transaction.transaction_date < next_month,
            )
            .all()
        )

        total_spent = sum(
            (row[0] for row in spent),
            Decimal("0.00"),
        )

        result.append({
            "id": budget.id,
            "category": budget.category,
            "month": budget.month,
            "limit_amount": budget.limit_amount,
            "spent": total_spent,
            "remaining": budget.limit_amount - total_spent,
            "percent": (
                float(total_spent / budget.limit_amount * 100)
                if budget.limit_amount
                else 0
            ),
        })

    return result


@app.post("/budgets", status_code=201)
def save_budget(
    payload: BudgetIn,
    db: Session = Depends(get_db),
):
    get_month_range(payload.month)

    item = (
        db.query(Budget)
        .filter(
            Budget.category == payload.category,
            Budget.month == payload.month,
        )
        .first()
    )

    if item:
        item.limit_amount = payload.limit_amount
    else:
        item = Budget(**payload.model_dump(), owner_id=current_user.id)
        db.add(item)

    db.commit()
    db.refresh(item)

    return {
        "id": item.id,
        "category": item.category,
        "month": item.month,
        "limit_amount": item.limit_amount,
    }


@app.delete("/budgets/{budget_id}", status_code=204)
def delete_budget(
    budget_id: int,
    db: Session = Depends(get_db),
):
    item = db.query(Budget).filter(
        Budget.id == budget_id
    ).first()

    if not item:
        raise HTTPException(404, "Budget not found")

    db.delete(item)
    db.commit()


# ---------------- CSV IMPORT ----------------

@app.post("/imports/csv")
async def import_csv(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    if not file.filename or not file.filename.lower().endswith(".csv"):
        raise HTTPException(400, "Please upload a CSV file")

    raw = await file.read()

    if len(raw) > 5 * 1024 * 1024:
        raise HTTPException(413, "CSV must be 5 MB or smaller")

    try:
        text = raw.decode("utf-8-sig")
        reader = csv.DictReader(io.StringIO(text))
    except Exception:
        raise HTTPException(400, "Could not read this CSV")

    if not reader.fieldnames:
        raise HTTPException(400, "CSV has no header row")

    fields = {
        item.strip().lower(): item
        for item in reader.fieldnames
    }

    def col(*names):
        for name in names:
            if name in fields:
                return fields[name]
        return None

    dcol = col("date", "transaction_date", "transaction date")
    desc = col("description", "narration", "details", "merchant")
    amountcol = col("amount", "value")
    typecol = col("direction", "type", "transaction_type")
    catcol = col("category")

    if not dcol or not desc or not amountcol:
        raise HTTPException(
            400,
            "CSV needs Date, Description and Amount columns. "
            "Optional: Type, Category.",
        )

    created = 0
    errors = []

    for line, row in enumerate(reader, start=2):
        try:
            dt = date.fromisoformat(row[dcol].strip())

            amount = Decimal(
                row[amountcol]
                .replace(",", "")
                .replace("₹", "")
                .strip()
            )

            if amount < 0:
                direction = "expense"
                amount = abs(amount)
            else:
                direction = (
                    row.get(typecol, "expense").strip().lower()
                    if typecol
                    else "expense"
                )

            if direction in ("debit", "withdrawal", "outflow"):
                direction = "expense"

            if direction in ("credit", "deposit", "inflow"):
                direction = "income"

            if direction not in ("income", "expense"):
                direction = "expense"

            if amount <= 0:
                continue

            item = Transaction(
                description=(
                    row[desc].strip()[:200]
                    or "Imported transaction"
                ),
                category=(
                    row.get(catcol, "Other").strip()[:80]
                    if catcol
                    else "Other"
                ) or "Other",
                amount=amount,
                direction=direction,
                transaction_date=dt,
            )

            db.add(item)
            created += 1

        except Exception:
            errors.append(line)

    db.commit()

    return {
        "imported": created,
        "skipped_rows": errors,
        "message": (
            f"Imported {created} transaction(s). "
            "Review your transaction list."
        ),
    }


# ---------------- CSV EXPORT ----------------

@app.get("/export/transactions")
def export_transactions(db: Session = Depends(get_db)):
    rows = (
        db.query(Transaction)
        .order_by(Transaction.transaction_date.desc())
        .all()
    )

    out = io.StringIO()
    writer = csv.writer(out)

    writer.writerow([
        "Date",
        "Description",
        "Category",
        "Amount",
        "Direction",
        "Notes",
    ])

    for row in rows:
        writer.writerow([
            row.transaction_date.isoformat(),
            row.description,
            row.category,
            str(row.amount),
            row.direction,
            row.notes or "",
        ])

    out.seek(0)

    return StreamingResponse(
        iter([out.getvalue()]),
        media_type="text/csv",
        headers={
            "Content-Disposition":
                'attachment; filename="finsight-transactions.csv"'
        },
    )


# ---------------- CLEAR DATA ----------------

@app.delete("/data", status_code=200)
def clear_data(db: Session = Depends(get_db)):
    db.query(Transaction).delete()
    db.query(Budget).delete()
    db.query(Account).delete()
    db.commit()

    return {
        "message": "All local FinSight data has been deleted."
    }


# ---------------- FINANCE ASSISTANT ----------------

@app.post("/assistant/query")
def assistant_query(
    payload: dict,
    db: Session = Depends(get_db),
):
    question = str(
        payload.get("question", "")
    ).lower().strip()

    if not question:
        raise HTTPException(400, "Enter a question")

    rows = db.query(Transaction).all()

    inc = sum(
        (row.amount for row in rows if row.direction == "income"),
        Decimal("0.00"),
    )

    exp = sum(
        (row.amount for row in rows if row.direction == "expense"),
        Decimal("0.00"),
    )

    if "income" in question or "salary" in question:
        count = len([
            row for row in rows
            if row.direction == "income"
        ])

        answer = (
            f"Your recorded income across {count} "
            f"income transaction(s) is {inc:.2f} INR."
        )

    elif "expense" in question or "spend" in question:
        count = len([
            row for row in rows
            if row.direction == "expense"
        ])

        answer = (
            f"Your recorded expenses across {count} "
            f"expense transaction(s) total {exp:.2f} INR."
        )

    elif "balance" in question or "cash flow" in question:
        answer = (
            f"Your recorded net cash flow is "
            f"{inc - exp:.2f} INR (income minus expenses)."
        )

    else:
        answer = (
            "I can currently answer questions about your "
            "recorded income, expenses, and net cash flow. "
            f"Your current net cash flow is {inc - exp:.2f} INR."
        )

    return {
        "answer": answer,
        "basis": (
            "Calculated from locally stored transactions. "
            "Transfers are excluded from income and expense totals."
        ),
    }
