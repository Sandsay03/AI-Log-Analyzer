from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base

# Database configuration
db_url = "postgresql://postgres:1234@localhost:5432"
engine = create_engine(db_url)
SessionLocal = sessionmaker(bind=engine)
Base = declarative_base()