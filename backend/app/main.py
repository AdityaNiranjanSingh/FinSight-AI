from collections import defaultdict
from datetime import date
from decimal import Decimal, InvalidOperation
import csv
import io
from typing import Optional

from fastapi import FastAPI, Depends, HTTPException, Query, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.core.database import engine, SessionLocal
from app.core.auth import get_current_user
from app.core.security import hash_password, verify_password, create_access_token
from app.models import User, Transaction, Account, Budget
from app.schemas import (
    RegisterIn, LoginIn, TokenOut, UserOut,
    TransactionCreate, TransactionUpdate, TransactionOut, SummaryOut,
    AccountIn, AccountOut, BudgetIn, BudgetOut,
)

app = FastAPI(title="FinSight AI", description="Personal Finance Intelligence Platform", version="2.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173", "http://127.0.0.1:5173",
        "http://localhost:5174", "http://127.0.0.1:5174",
        "https://finsight-ai-web-lovat.vercel.app",
    ],
    allow_credentials=True, allow_methods=["*"], allow_headers=["*"],
)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def owned_transactions(db: Session, user: User):
    return db.query(Transaction).filter(Transaction.owner_id == user.id)


def owned_account(db: Session, user: User, account_id: int):
    return db.query(Account).filter(Account.id == account_id, Account.owner_id == user.id).first()


def month_range(month: str):
    try:
        if len(month) != 7 or month[4] != "-":
            raise ValueError
        year, number = map(int, month.split("-"))
        start = date(year, number, 1)
        end = date(year + 1, 1, 1) if number == 12 else date(year, number + 1, 1)
        return start, end
    except (ValueError, TypeError):
        raise HTTPException(400, "Month must be in YYYY-MM format")


@app.get("/")
def home():
    return {"message": "Welcome to FinSight AI", "status": "healthy", "version": "2.0.0"}


@app.get("/health")
def health():
    return {"status": "healthy", "database": engine.dialect.name}


# Authentication
@app.post("/auth/register", response_model=TokenOut, status_code=201)
def register(payload: RegisterIn, db: Session = Depends(get_db)):
    email = str(payload.email).strip().lower()
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(409, "An account with this email already exists")
    user = User(name=payload.name.strip(), email=email, hashed_password=hash_password(payload.password))
    db.add(user)
    db.commit()
    db.refresh(user)
    return TokenOut(access_token=create_access_token(str(user.id)), user=UserOut(id=user.id, name=user.name, email=user.email))


@app.post("/auth/login", response_model=TokenOut)
def login(payload: LoginIn, db: Session = Depends(get_db)):
    email = str(payload.email).strip().lower()
    user = db.query(User).filter(User.email == email).first()
    if user is None or not user.hashed_password or not verify_password(payload.password, user.hashed_password):
        raise HTTPException(401, "Incorrect email or password", headers={"WWW-Authenticate": "Bearer"})
    return TokenOut(access_token=create_access_token(str(user.id)), user=UserOut(id=user.id, name=user.name, email=user.email))


@app.get("/auth/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return UserOut(id=user.id, name=user.name, email=user.email)


# Transactions
@app.get("/transactions", response_model=list[TransactionOut])
def list_transactions(
    start_date: Optional[date] = None, end_date: Optional[date] = None,
    direction: Optional[str] = Query(None, pattern="^(income|expense|transfer|refund)$"),
    category: Optional[str] = None, account_id: Optional[int] = None,
    db: Session = Depends(get_db), user: User = Depends(get_current_user),
):
    q = owned_transactions(db, user)
    if start_date: q = q.filter(Transaction.transaction_date >= start_date)
    if end_date: q = q.filter(Transaction.transaction_date <= end_date)
    if direction: q = q.filter(Transaction.direction == direction)
    if category: q = q.filter(Transaction.category == category)
    if account_id: q = q.filter(Transaction.account_id == account_id)
    return q.order_by(Transaction.transaction_date.desc(), Transaction.id.desc()).all()


@app.post("/transactions", response_model=TransactionOut, status_code=201)
def create_transaction(payload: TransactionCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if payload.account_id is not None and not owned_account(db, user, payload.account_id):
        raise HTTPException(404, "Account not found")
    item = Transaction(**payload.model_dump(), owner_id=user.id)
    db.add(item); db.commit(); db.refresh(item)
    return item


@app.patch("/transactions/{transaction_id}", response_model=TransactionOut)
def update_transaction(transaction_id: int, payload: TransactionUpdate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    item = owned_transactions(db, user).filter(Transaction.id == transaction_id).first()
    if not item: raise HTTPException(404, "Transaction not found")
    data = payload.model_dump(exclude_unset=True)
    if data.get("account_id") is not None and not owned_account(db, user, data["account_id"]):
        raise HTTPException(404, "Account not found")
    for key, value in data.items(): setattr(item, key, value)
    db.commit(); db.refresh(item)
    return item


@app.delete("/transactions/{transaction_id}", status_code=204)
def delete_transaction(transaction_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    item = owned_transactions(db, user).filter(Transaction.id == transaction_id).first()
    if not item: raise HTTPException(404, "Transaction not found")
    db.delete(item); db.commit()


# Analytics
@app.get("/analytics/summary", response_model=SummaryOut)
def summary(start_date: Optional[date] = None, end_date: Optional[date] = None, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    q = owned_transactions(db, user)
    if start_date: q = q.filter(Transaction.transaction_date >= start_date)
    if end_date: q = q.filter(Transaction.transaction_date <= end_date)
    rows = q.all()
    income = sum((r.amount for r in rows if r.direction == "income"), Decimal("0.00"))
    expenses = sum((r.amount for r in rows if r.direction == "expense"), Decimal("0.00"))
    net = income - expenses
    return SummaryOut(income=income, expenses=expenses, net_cash_flow=net, balance=net, transaction_count=len(rows))


@app.get("/analytics/categories")
def category_analytics(month: Optional[str] = None, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    q = owned_transactions(db, user).filter(Transaction.direction == "expense")
    if month:
        start, end = month_range(month)
        q = q.filter(Transaction.transaction_date >= start, Transaction.transaction_date < end)
    totals = defaultdict(lambda: Decimal("0.00"))
    for row in q.all(): totals[row.category] += row.amount
    return [{"category": k, "total": v} for k, v in sorted(totals.items(), key=lambda x: x[1], reverse=True)]


@app.get("/analytics/monthly")
def monthly_analytics(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    buckets = defaultdict(lambda: {"income": Decimal("0.00"), "expenses": Decimal("0.00")})
    for row in owned_transactions(db, user).all():
        key = row.transaction_date.strftime("%Y-%m")
        if row.direction == "income": buckets[key]["income"] += row.amount
        elif row.direction == "expense": buckets[key]["expenses"] += row.amount
    return [{"month": k, "income": v["income"], "expenses": v["expenses"], "net": v["income"] - v["expenses"]} for k, v in sorted(buckets.items())]


# Insights
@app.get("/insights/recurring")
def recurring_insights(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    groups = defaultdict(list)
    for row in owned_transactions(db, user).filter(Transaction.direction == "expense").order_by(Transaction.transaction_date).all():
        groups[" ".join(row.description.lower().split())].append(row)
    result = []
    for items in groups.values():
        if len(items) >= 2:
            amounts = [float(x.amount) for x in items]
            result.append({"description": items[-1].description, "occurrences": len(items), "average_amount": round(sum(amounts)/len(amounts), 2), "last_date": items[-1].transaction_date.isoformat(), "confidence": "medium" if len(items) < 3 else "high"})
    return sorted(result, key=lambda x: x["occurrences"], reverse=True)


@app.get("/insights/anomalies")
def anomaly_insights(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    rows = owned_transactions(db, user).filter(Transaction.direction == "expense").all()
    if len(rows) < 3: return []
    values = [float(x.amount) for x in rows]; average = sum(values)/len(values)
    return [{"id": x.id, "description": x.description, "amount": x.amount, "date": x.transaction_date.isoformat(), "message": "This expense is notably higher than your average recorded expense. Please review."} for x in rows if float(x.amount) > max(average*2.5, average+1000)]


@app.get("/insights/forecast")
def forecast_insight(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    data = monthly_analytics(db, user)
    recent = data[-3:]
    if not recent: return {"available": False, "message": "Add transactions across one or more months to build a simple baseline."}
    values = [float(x["expenses"]) for x in recent]
    return {"available": True, "estimated_next_month_expenses": round(sum(values)/len(values), 2), "based_on_months": len(values), "method": "Simple average of the latest three available calendar months", "disclaimer": "A rough historical baseline, not a guarantee or financial recommendation."}


# Accounts
@app.get("/accounts", response_model=list[AccountOut])
def accounts(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return db.query(Account).filter(Account.owner_id == user.id).order_by(Account.name).all()


@app.post("/accounts", response_model=AccountOut, status_code=201)
def add_account(payload: AccountIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    item = Account(**payload.model_dump(), owner_id=user.id)
    db.add(item); db.commit(); db.refresh(item)
    return item


@app.patch("/accounts/{account_id}", response_model=AccountOut)
def edit_account(account_id: int, payload: AccountIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    item = owned_account(db, user, account_id)
    if not item: raise HTTPException(404, "Account not found")
    for key, value in payload.model_dump().items(): setattr(item, key, value)
    db.commit(); db.refresh(item)
    return item


@app.delete("/accounts/{account_id}", status_code=204)
def remove_account(account_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    item = owned_account(db, user, account_id)
    if not item: raise HTTPException(404, "Account not found")
    owned_transactions(db, user).filter(Transaction.account_id == account_id).update({Transaction.account_id: None})
    db.delete(item); db.commit()


# Budgets
@app.get("/budgets")
def list_budgets(month: Optional[str] = None, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    q = db.query(Budget).filter(Budget.owner_id == user.id)
    if month: month_range(month); q = q.filter(Budget.month == month)
    result = []
    for budget in q.order_by(Budget.month.desc(), Budget.category).all():
        start, end = month_range(budget.month)
        spent = owned_transactions(db, user).filter(Transaction.category == budget.category, Transaction.direction == "expense", Transaction.transaction_date >= start, Transaction.transaction_date < end).with_entities(Transaction.amount).all()
        total = sum((x[0] for x in spent), Decimal("0.00"))
        result.append({"id": budget.id, "category": budget.category, "month": budget.month, "limit_amount": budget.limit_amount, "spent": total, "remaining": budget.limit_amount-total, "percent": float(total/budget.limit_amount*100) if budget.limit_amount else 0})
    return result


@app.post("/budgets", status_code=201)
def save_budget(payload: BudgetIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    month_range(payload.month)
    item = db.query(Budget).filter(Budget.owner_id == user.id, Budget.category == payload.category, Budget.month == payload.month).first()
    if item: item.limit_amount = payload.limit_amount
    else:
        item = Budget(**payload.model_dump(), owner_id=user.id); db.add(item)
    db.commit(); db.refresh(item)
    return {"id": item.id, "category": item.category, "month": item.month, "limit_amount": item.limit_amount}


@app.delete("/budgets/{budget_id}", status_code=204)
def delete_budget(budget_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    item = db.query(Budget).filter(Budget.id == budget_id, Budget.owner_id == user.id).first()
    if not item: raise HTTPException(404, "Budget not found")
    db.delete(item); db.commit()


# CSV
@app.post("/imports/csv")
async def import_csv(file: UploadFile = File(...), db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if not file.filename or not file.filename.lower().endswith(".csv"): raise HTTPException(400, "Please upload a CSV file")
    raw = await file.read()
    if len(raw) > 5*1024*1024: raise HTTPException(413, "CSV must be 5 MB or smaller")
    try: reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig")))
    except UnicodeDecodeError: raise HTTPException(400, "CSV must be UTF-8 encoded")
    if not reader.fieldnames: raise HTTPException(400, "CSV has no header row")
    fields = {x.strip().lower(): x for x in reader.fieldnames}
    def col(*names):
        return next((fields[n] for n in names if n in fields), None)
    dcol, desc, amountcol = col("date", "transaction_date", "transaction date"), col("description", "narration", "details", "merchant"), col("amount", "value")
    typecol, catcol = col("direction", "type", "transaction_type"), col("category")
    if not dcol or not desc or not amountcol: raise HTTPException(400, "CSV needs Date, Description and Amount columns. Optional: Type, Category.")
    created, errors = 0, []
    for line, row in enumerate(reader, start=2):
        try:
            dt = date.fromisoformat(row[dcol].strip())
            amount = Decimal(row[amountcol].replace(",", "").replace("₹", "").strip())
            direction = row.get(typecol, "expense").strip().lower() if typecol else "expense"
            if amount < 0: direction, amount = "expense", abs(amount)
            if direction in ("debit", "withdrawal", "outflow"): direction = "expense"
            if direction in ("credit", "deposit", "inflow"): direction = "income"
            if direction not in ("income", "expense"): direction = "expense"
            if amount <= 0: continue
            db.add(Transaction(owner_id=user.id, description=(row[desc].strip() or "Imported transaction")[:200], category=(row.get(catcol, "Other").strip() or "Other")[:80], amount=amount, direction=direction, transaction_date=dt))
            created += 1
        except (ValueError, InvalidOperation, AttributeError, KeyError):
            errors.append(line)
    db.commit()
    return {"imported": created, "skipped_rows": errors, "message": f"Imported {created} transaction(s). Review your transaction list."}


@app.get("/export/transactions")
def export_transactions(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    rows = owned_transactions(db, user).order_by(Transaction.transaction_date.desc()).all()
    out = io.StringIO(); writer = csv.writer(out)
    writer.writerow(["Date", "Description", "Category", "Amount", "Direction", "Notes"])
    for row in rows: writer.writerow([row.transaction_date.isoformat(), row.description, row.category, str(row.amount), row.direction, row.notes or ""])
    out.seek(0)
    return StreamingResponse(iter([out.getvalue()]), media_type="text/csv", headers={"Content-Disposition": 'attachment; filename="finsight-transactions.csv"'})


@app.delete("/data")
def clear_data(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    owned_transactions(db, user).delete(synchronize_session=False)
    db.query(Budget).filter(Budget.owner_id == user.id).delete(synchronize_session=False)
    db.query(Account).filter(Account.owner_id == user.id).delete(synchronize_session=False)
    db.commit()
    return {"message": "Your FinSight data has been deleted."}


@app.post("/assistant/query")
def assistant_query(payload: dict, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    question = str(payload.get("question", "")).lower().strip()
    if not question: raise HTTPException(400, "Enter a question")
    rows = owned_transactions(db, user).all()
    income = sum((x.amount for x in rows if x.direction == "income"), Decimal("0.00"))
    expenses = sum((x.amount for x in rows if x.direction == "expense"), Decimal("0.00"))
    if "income" in question or "salary" in question:
        count = sum(1 for x in rows if x.direction == "income")
        answer = f"Your recorded income across {count} income transaction(s) is {income:.2f} INR."
    elif "expense" in question or "spend" in question:
        count = sum(1 for x in rows if x.direction == "expense")
        answer = f"Your recorded expenses across {count} expense transaction(s) total {expenses:.2f} INR."
    else:
        answer = f"Your recorded net cash flow is {income-expenses:.2f} INR (income minus expenses)."
    return {"answer": answer, "basis": "Calculated from your account's recorded transactions. Transfers are excluded from income and expense totals."}
