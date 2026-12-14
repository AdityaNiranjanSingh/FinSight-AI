from app.core.database import Base, engine
from app.models import User, Transaction, Account, Budget
Base.metadata.create_all(bind=engine)
print("FinSight AI database initialized successfully!")
