import os

from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker, declarative_base

# Explicitly use the PostgreSQL driver provided by requirements.txt.
db_url = make_url(os.getenv("DATABASE_URL", "postgresql://postgres:1234@localhost:5432/postgres"))
if db_url.drivername in ("postgresql", "postgres"):
    db_url = db_url.set(drivername="postgresql+psycopg2")
engine = create_engine(db_url)
SessionLocal = sessionmaker(bind=engine)
Base = declarative_base()
