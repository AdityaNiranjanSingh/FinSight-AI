from datetime import date, datetime
from decimal import Decimal
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

Direction = Literal["income", "expense", "transfer", "refund"]


class RegisterIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    email: EmailStr
    password: str = Field(min_length=10, max_length=128)


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class UserOut(BaseModel):
    id: int
    name: str
    email: EmailStr


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class TransactionCreate(BaseModel):
    description: str = Field(min_length=1, max_length=200)
    category: str = Field(default="Other", min_length=1, max_length=80)
    amount: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    direction: Direction
    transaction_date: date
    notes: Optional[str] = Field(default=None, max_length=500)
    account_id: Optional[int] = None


class TransactionUpdate(BaseModel):
    description: Optional[str] = Field(default=None, min_length=1, max_length=200)
    category: Optional[str] = Field(default=None, min_length=1, max_length=80)
    amount: Optional[Decimal] = Field(default=None, gt=0, max_digits=12, decimal_places=2)
    direction: Optional[Direction] = None
    transaction_date: Optional[date] = None
    notes: Optional[str] = Field(default=None, max_length=500)
    account_id: Optional[int] = None


class TransactionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    description: str
    category: str
    amount: Decimal
    direction: str
    transaction_date: date
    notes: Optional[str] = None
    account_id: Optional[int] = None
    created_at: Optional[datetime] = None


class SummaryOut(BaseModel):
    income: Decimal
    expenses: Decimal
    net_cash_flow: Decimal
    balance: Decimal
    transaction_count: int


class AccountIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    institution: Optional[str] = Field(default=None, max_length=100)
    account_type: str = Field(default="Cash", max_length=40)
    currency: str = Field(default="INR", min_length=3, max_length=3)
    opening_balance: Decimal = Decimal("0.00")


class AccountOut(AccountIn):
    model_config = ConfigDict(from_attributes=True)
    id: int


class BudgetIn(BaseModel):
    category: str = Field(min_length=1, max_length=80)
    month: str = Field(pattern=r"^\d{4}-\d{2}$")
    limit_amount: Decimal = Field(gt=0, max_digits=12, decimal_places=2)


class BudgetOut(BudgetIn):
    model_config = ConfigDict(from_attributes=True)
    id: int
