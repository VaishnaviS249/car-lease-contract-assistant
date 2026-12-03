import os
import logging
from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker
from dotenv import load_dotenv

logger = logging.getLogger(__name__)

# Ensure .env is loaded from the project root
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
load_dotenv(os.path.join(BASE_DIR, ".env"))

DATABASE_URL = os.getenv("DATABASE_URL")
sqlite_path = os.path.join(BASE_DIR, "leaseguard.db").replace("\\", "/")
fallback_url = f"sqlite:///{sqlite_path}"

# Fix legacy Heroku/Render/Supabase postgres:// scheme to postgresql://
if DATABASE_URL and DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql://", 1)

active_url = fallback_url
if DATABASE_URL and DATABASE_URL.strip() and not DATABASE_URL.startswith("sqlite"):
    try:
        # Test connection with a 10s timeout to allow serverless PostgreSQL (e.g. Neon) cold wake-ups
        test_engine = create_engine(DATABASE_URL, connect_args={"connect_timeout": 10} if "postgresql" in DATABASE_URL else {})
        with test_engine.connect() as conn:
            active_url = DATABASE_URL
            logger.info("Connected to PostgreSQL database successfully.")
    except Exception as e:
        logger.warning(f"PostgreSQL connection unavailable ({e}). Falling back to local SQLite ({sqlite_path}).")
        active_url = fallback_url
else:
    active_url = fallback_url

if active_url.startswith("sqlite"):
    connect_args = {"check_same_thread": False}
elif "postgresql" in active_url:
    connect_args = {"connect_timeout": 10}
else:
    connect_args = {}

engine = create_engine(active_url, connect_args=connect_args, pool_pre_ping=True)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
