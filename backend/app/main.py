from datetime import date, datetime
from decimal import Decimal
from typing import Optional
from collections import defaultdict
import csv, io, sqlite3
from fastapi import FastAPI, Depends, HTTPException, Query, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from sqlalchemy import func
from app.core.database import Base, engine, SessionLocal, DB_PATH
from app.models import Transaction, Account, Budget
from app.schemas import TransactionCreate, TransactionUpdate, TransactionOut, SummaryOut, AccountIn, AccountOut, BudgetIn, BudgetOut

app = FastAPI(title="FinSight AI", description="Personal Finance Intelligence Platform", version="1.0.0")
# Vite proxies /api to FastAPI; CORS remains permissive for local development and common ports.
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173", "http://127.0.0.1:5173", "http://localhost:5174", "http://127.0.0.1:5174"], allow_credentials=True, allow_methods=["*"], allow_headers=["*"])

@app.on_event("startup")
def startup():
    Base.metadata.create_all(bind=engine)
    # Upgrade the earlier Milestone-2 SQLite schema in place so existing records survive.
    con = sqlite3.connect(str(DB_PATH))
    try:
        row = con.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='transactions'").fetchone()
        if row and "direction IN ('income', 'expense')" in (row[0] or ''):
            cols = {r[1] for r in con.execute("PRAGMA table_info(transactions)").fetchall()}
            account_expr = "account_id" if "account_id" in cols else "NULL"
            con.execute("PRAGMA foreign_keys=OFF")
            con.execute("""CREATE TABLE transactions_new (
                id INTEGER PRIMARY KEY, description VARCHAR(200) NOT NULL,
                category VARCHAR(80) NOT NULL, amount NUMERIC(12,2) NOT NULL,
                direction VARCHAR(10) NOT NULL CHECK(direction IN ('income','expense','transfer','refund')),
                transaction_date DATE NOT NULL, notes VARCHAR(500), account_id INTEGER,
                created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                CHECK(amount > 0), FOREIGN KEY(account_id) REFERENCES accounts(id) ON DELETE SET NULL
            )""")
            con.execute(f"INSERT INTO transactions_new (id,description,category,amount,direction,transaction_date,notes,account_id,created_at) SELECT id,description,category,amount,direction,transaction_date,notes,{account_expr},created_at FROM transactions")
            con.execute("DROP TABLE transactions")
            con.execute("ALTER TABLE transactions_new RENAME TO transactions")
            con.execute("CREATE INDEX IF NOT EXISTS ix_transactions_transaction_date ON transactions(transaction_date)")
            con.execute("CREATE INDEX IF NOT EXISTS ix_transactions_direction ON transactions(direction)")
            con.execute("CREATE INDEX IF NOT EXISTS ix_transactions_category ON transactions(category)")
            con.commit()
    finally:
        con.close()

def get_db():
    db = SessionLocal()
    try: yield db
    finally: db.close()

def tx_query(db, start_date=None, end_date=None):
    q = db.query(Transaction)
    if start_date: q = q.filter(Transaction.transaction_date >= start_date)
    if end_date: q = q.filter(Transaction.transaction_date <= end_date)
    return q

@app.get("/")
def home(): return {"message":"Welcome to FinSight AI", "status":"healthy", "version":"1.0.0"}
@app.get("/health")
def health(): return {"status":"healthy", "database":"sqlite"}

@app.get("/transactions", response_model=list[TransactionOut])
def list_transactions(start_date: Optional[date]=None, end_date: Optional[date]=None, direction: Optional[str]=Query(None, pattern="^(income|expense|transfer|refund)$"), category: Optional[str]=None, account_id: Optional[int]=None, db: Session=Depends(get_db)):
    q=tx_query(db,start_date,end_date)
    if direction: q=q.filter(Transaction.direction==direction)
    if category: q=q.filter(Transaction.category==category)
    if account_id: q=q.filter(Transaction.account_id==account_id)
    return q.order_by(Transaction.transaction_date.desc(),Transaction.id.desc()).all()

@app.post("/transactions", response_model=TransactionOut, status_code=201)
def create_transaction(payload: TransactionCreate, db: Session=Depends(get_db)):
    if payload.account_id and not db.query(Account).filter(Account.id==payload.account_id).first(): raise HTTPException(404,"Account not found")
    item=Transaction(**payload.model_dump()); db.add(item); db.commit(); db.refresh(item); return item
@app.patch("/transactions/{transaction_id}", response_model=TransactionOut)
def update_transaction(transaction_id:int,payload:TransactionUpdate,db:Session=Depends(get_db)):
    item=db.query(Transaction).filter(Transaction.id==transaction_id).first()
    if not item: raise HTTPException(404,"Transaction not found")
    data=payload.model_dump(exclude_unset=True)
    if data.get("account_id") and not db.query(Account).filter(Account.id==data["account_id"]).first(): raise HTTPException(404,"Account not found")
    for k,v in data.items(): setattr(item,k,v)
    db.commit(); db.refresh(item); return item
@app.delete("/transactions/{transaction_id}",status_code=204)
def delete_transaction(transaction_id:int,db:Session=Depends(get_db)):
    item=db.query(Transaction).filter(Transaction.id==transaction_id).first()
    if not item: raise HTTPException(404,"Transaction not found")
    db.delete(item); db.commit()

@app.get("/analytics/summary",response_model=SummaryOut)
def summary(start_date:Optional[date]=None,end_date:Optional[date]=None,db:Session=Depends(get_db)):
    rows=tx_query(db,start_date,end_date).all()
    inc=sum((r.amount for r in rows if r.direction=="income"),Decimal("0.00"))
    exp=sum((r.amount for r in rows if r.direction=="expense"),Decimal("0.00"))
    net=inc-exp
    return SummaryOut(income=inc,expenses=exp,net_cash_flow=net,balance=net,transaction_count=len(rows))
@app.get("/analytics/categories")
def category_analytics(month:Optional[str]=None,db:Session=Depends(get_db)):
    q=db.query(Transaction).filter(Transaction.direction=="expense")
    if month: q=q.filter(func.strftime('%Y-%m',Transaction.transaction_date)==month)
    rows=q.all(); totals=defaultdict(Decimal)
    for r in rows: totals[r.category]+=r.amount
    return [{"category":k,"total":v} for k,v in sorted(totals.items(),key=lambda x:x[1],reverse=True)]
@app.get("/analytics/monthly")
def monthly_analytics(db:Session=Depends(get_db)):
    rows=db.query(Transaction).all(); buckets=defaultdict(lambda:{"income":Decimal("0.00"),"expenses":Decimal("0.00")})
    for r in rows:
        key=r.transaction_date.strftime('%Y-%m')
        if r.direction=="income": buckets[key]["income"]+=r.amount
        elif r.direction=="expense": buckets[key]["expenses"]+=r.amount
    return [{"month":k,"income":v["income"],"expenses":v["expenses"],"net":v["income"]-v["expenses"]} for k,v in sorted(buckets.items())]

@app.get("/insights/recurring")
def recurring_insights(db:Session=Depends(get_db)):
    groups=defaultdict(list)
    for row in db.query(Transaction).filter(Transaction.direction=="expense").order_by(Transaction.transaction_date).all():
        key=" ".join(row.description.lower().split())
        groups[key].append(row)
    result=[]
    for key,items in groups.items():
        if len(items)>=2:
            amounts=[float(x.amount) for x in items]
            avg=sum(amounts)/len(amounts)
            result.append({"description":items[-1].description,"occurrences":len(items),"average_amount":round(avg,2),"last_date":items[-1].transaction_date.isoformat(),"confidence":"medium" if len(items)<3 else "high"})
    return sorted(result,key=lambda x:x["occurrences"],reverse=True)

@app.get("/insights/anomalies")
def anomaly_insights(db:Session=Depends(get_db)):
    rows=db.query(Transaction).filter(Transaction.direction=="expense").all()
    if len(rows)<3: return []
    values=[float(r.amount) for r in rows]; avg=sum(values)/len(values)
    return [{"id":r.id,"description":r.description,"amount":r.amount,"date":r.transaction_date.isoformat(),"message":"This expense is notably higher than your average recorded expense. Please review."} for r in rows if float(r.amount)>max(avg*2.5,avg+1000)]

@app.get("/insights/forecast")
def forecast_insight(db:Session=Depends(get_db)):
    data=monthly_analytics(db)
    recent=data[-3:]
    if not recent: return {"available":False,"message":"Add transactions across one or more months to build a simple baseline."}
    vals=[float(x["expenses"]) for x in recent]
    return {"available":True,"estimated_next_month_expenses":round(sum(vals)/len(vals),2),"based_on_months":len(vals),"method":"Simple average of the latest three available calendar months","disclaimer":"A rough historical baseline, not a guarantee or financial recommendation."}

@app.get("/accounts",response_model=list[AccountOut])
def accounts(db:Session=Depends(get_db)): return db.query(Account).order_by(Account.name).all()
@app.post("/accounts",response_model=AccountOut,status_code=201)
def add_account(payload:AccountIn,db:Session=Depends(get_db)):
    item=Account(**payload.model_dump()); db.add(item); db.commit(); db.refresh(item); return item
@app.patch("/accounts/{account_id}",response_model=AccountOut)
def edit_account(account_id:int,payload:AccountIn,db:Session=Depends(get_db)):
    item=db.query(Account).filter(Account.id==account_id).first()
    if not item: raise HTTPException(404,"Account not found")
    for k,v in payload.model_dump().items(): setattr(item,k,v)
    db.commit(); db.refresh(item); return item
@app.delete("/accounts/{account_id}",status_code=204)
def remove_account(account_id:int,db:Session=Depends(get_db)):
    item=db.query(Account).filter(Account.id==account_id).first()
    if not item: raise HTTPException(404,"Account not found")
    db.query(Transaction).filter(Transaction.account_id==account_id).update({Transaction.account_id:None}); db.delete(item); db.commit()

@app.get("/budgets")
def list_budgets(month:Optional[str]=None,db:Session=Depends(get_db)):
    q=db.query(Budget)
    if month: q=q.filter(Budget.month==month)
    result=[]
    for b in q.order_by(Budget.month.desc(),Budget.category).all():
        spent=db.query(func.sum(Transaction.amount)).filter(Transaction.category==b.category,Transaction.direction=="expense",func.strftime('%Y-%m',Transaction.transaction_date)==b.month).scalar() or Decimal("0.00")
        result.append({"id":b.id,"category":b.category,"month":b.month,"limit_amount":b.limit_amount,"spent":spent,"remaining":b.limit_amount-spent,"percent":float(spent/b.limit_amount*100) if b.limit_amount else 0})
    return result
@app.post("/budgets",status_code=201)
def save_budget(payload:BudgetIn,db:Session=Depends(get_db)):
    item=db.query(Budget).filter(Budget.category==payload.category,Budget.month==payload.month).first()
    if item: item.limit_amount=payload.limit_amount
    else: item=Budget(**payload.model_dump()); db.add(item)
    db.commit(); db.refresh(item); return {"id":item.id,"category":item.category,"month":item.month,"limit_amount":item.limit_amount}
@app.delete("/budgets/{budget_id}",status_code=204)
def delete_budget(budget_id:int,db:Session=Depends(get_db)):
    item=db.query(Budget).filter(Budget.id==budget_id).first()
    if not item: raise HTTPException(404,"Budget not found")
    db.delete(item); db.commit()

@app.post("/imports/csv")
async def import_csv(file:UploadFile=File(...),db:Session=Depends(get_db)):
    if not file.filename.lower().endswith('.csv'): raise HTTPException(400,"Please upload a CSV file")
    raw=await file.read()
    if len(raw)>5*1024*1024: raise HTTPException(413,"CSV must be 5 MB or smaller")
    try: text=raw.decode('utf-8-sig'); reader=csv.DictReader(io.StringIO(text))
    except Exception: raise HTTPException(400,"Could not read this CSV")
    if not reader.fieldnames: raise HTTPException(400,"CSV has no header row")
    fields={x.strip().lower():x for x in reader.fieldnames}
    def col(*names):
        for n in names:
            if n in fields:return fields[n]
        return None
    dcol=col('date','transaction_date','transaction date'); desc=col('description','narration','details','merchant'); amountcol=col('amount','value'); typecol=col('direction','type','transaction_type'); catcol=col('category')
    if not dcol or not desc or not amountcol: raise HTTPException(400,"CSV needs Date, Description and Amount columns. Optional: Type, Category.")
    created=0; errors=[]
    for line,row in enumerate(reader,start=2):
        try:
            dt=date.fromisoformat(row[dcol].strip())
            amount=Decimal(row[amountcol].replace(',','').replace('₹','').strip())
            if amount<0: direction='expense'; amount=abs(amount)
            else: direction=(row.get(typecol,'expense').strip().lower() if typecol else 'expense')
            if direction in ('debit','withdrawal','outflow'): direction='expense'
            if direction in ('credit','deposit','inflow'): direction='income'
            if direction not in ('income','expense'): direction='expense'
            if amount<=0: continue
            item=Transaction(description=row[desc].strip()[:200] or 'Imported transaction',category=(row.get(catcol,'Other').strip() if catcol else 'Other')[:80] or 'Other',amount=amount,direction=direction,transaction_date=dt)
            db.add(item); created+=1
        except Exception: errors.append(line)
    db.commit()
    return {"imported":created,"skipped_rows":errors,"message":f"Imported {created} transaction(s). Review your transaction list."}
@app.get("/export/transactions")
def export_transactions(db:Session=Depends(get_db)):
    rows=db.query(Transaction).order_by(Transaction.transaction_date.desc()).all()
    out=io.StringIO(); w=csv.writer(out); w.writerow(['Date','Description','Category','Amount','Direction','Notes'])
    for r in rows:w.writerow([r.transaction_date.isoformat(),r.description,r.category,str(r.amount),r.direction,r.notes or ''])
    out.seek(0)
    return StreamingResponse(iter([out.getvalue()]),media_type='text/csv',headers={'Content-Disposition':'attachment; filename="finsight-transactions.csv"'})
@app.delete("/data",status_code=200)
def clear_data(db:Session=Depends(get_db)):
    db.query(Transaction).delete(); db.query(Budget).delete(); db.query(Account).delete(); db.commit(); return {"message":"All local FinSight data has been deleted."}
@app.post("/assistant/query")
def assistant_query(payload:dict,db:Session=Depends(get_db)):
    question=str(payload.get('question','')).lower().strip()
    if not question: raise HTTPException(400,"Enter a question")
    rows=db.query(Transaction).all(); inc=sum((r.amount for r in rows if r.direction=='income'),Decimal('0.00')); exp=sum((r.amount for r in rows if r.direction=='expense'),Decimal('0.00'))
    if 'income' in question or 'salary' in question: answer=f"Your recorded income across {len([r for r in rows if r.direction=='income'])} income transaction(s) is {inc:.2f} INR."
    elif 'expense' in question or 'spend' in question: answer=f"Your recorded expenses across {len([r for r in rows if r.direction=='expense'])} expense transaction(s) total {exp:.2f} INR."
    elif 'balance' in question or 'cash flow' in question: answer=f"Your recorded net cash flow is {inc-exp:.2f} INR (income minus expenses)."
    else: answer=f"I can currently answer questions about your recorded income, expenses, and net cash flow. Your current net cash flow is {inc-exp:.2f} INR."
    return {"answer":answer,"basis":"Calculated from locally stored transactions. Transfers are excluded from income and expense totals."}
