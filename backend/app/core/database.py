
import os
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

DATABASE_URL = os.getenv("DATABASE_URL")

if DATABASE_URL:
    # Render PostgreSQL connection URLs may use postgres://.
    DATABASE_URL = DATABASE_URL.replace(
        "postgres://", "postgresql://", 1
    )
    # Use psycopg 3 with SQLAlchemy.
    if DATABASE_URL.startswith("postgresql://"):
        DATABASE_URL = DATABASE_URL.replace(
            "postgresql://", "postgresql+psycopg://", 1
        )
else:
    DB_PATH = Path(__file__).resolve().parents[2] / "finsight.db"
    DATABASE_URL = f"sqlite:///{DB_PATH.as_posix()}"

connect_args = (
    {"check_same_thread": False}
    if DATABASE_URL.startswith("sqlite")
    else {}
)

engine = create_engine(
    DATABASE_URL,
    connect_args=connect_args,
)

SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine,
)

Base = declarative_base()
