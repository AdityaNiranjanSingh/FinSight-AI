from sqlalchemy import (
    Column, Integer, String, Date, Numeric, DateTime, ForeignKey,
    CheckConstraint, Index,
)
from sqlalchemy.sql import func
from app.core.database import Base


class Transaction(Base):
    __tablename__ = "transactions"
    __table_args__ = (
        CheckConstraint(
            "direction IN ('income', 'expense', 'transfer', 'refund')",
            name="ck_transaction_direction",
        ),
        CheckConstraint("amount > 0", name="ck_transaction_amount_positive"),
        Index("ix_transactions_owner_date", "owner_id", "transaction_date"),
    )

    id = Column(Integer, primary_key=True, index=True)
    owner_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    description = Column(String(200), nullable=False)
    category = Column(String(80), nullable=False, default="Other", index=True)
    amount = Column(Numeric(12, 2), nullable=False)
    direction = Column(String(10), nullable=False, index=True)
    transaction_date = Column(Date, nullable=False, index=True)
    notes = Column(String(500), nullable=True)
    account_id = Column(Integer, ForeignKey("accounts.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class Account(Base):
    __tablename__ = "accounts"

    id = Column(Integer, primary_key=True, index=True)
    owner_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(100), nullable=False)
    institution = Column(String(100), nullable=True)
    account_type = Column(String(40), nullable=False, default="Cash")
    currency = Column(String(3), nullable=False, default="INR")
    opening_balance = Column(Numeric(12, 2), nullable=False, default=0)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class Budget(Base):
    __tablename__ = "budgets"

    id = Column(Integer, primary_key=True, index=True)
    owner_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    category = Column(String(80), nullable=False, index=True)
    month = Column(String(7), nullable=False, index=True)
    limit_amount = Column(Numeric(12, 2), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
