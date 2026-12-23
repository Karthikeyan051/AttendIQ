"""
PostgreSQL Database Connection & Initialization.
Automatically creates the pgvector extension and database tables.
"""

import os
from pathlib import Path
import yaml
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker, Session
from brain.db.models import Base

_ROOT = Path(__file__).resolve().parents[2]
_DEFAULT_CONFIG = _ROOT / "configs" / "config.yaml"


def get_db_url(config_path: str | Path | None = None) -> str:
    env_url = os.getenv("DATABASE_URL")
    if env_url:
        return env_url

    p = Path(config_path) if config_path else _DEFAULT_CONFIG
    db_cfg: dict = {}
    if p.exists():
        with open(p, "r", encoding="utf-8") as f:
            cfg = yaml.safe_load(f) or {}
            db_cfg = cfg.get("database", {}) or {}
            if "url" in db_cfg:
                return db_cfg["url"]

    user = os.getenv("POSTGRES_USER", db_cfg.get("user", "postgres"))
    pw = os.getenv("POSTGRES_PASSWORD", db_cfg.get("password", "postgrespassword"))
    host = os.getenv("POSTGRES_HOST", db_cfg.get("host", "localhost"))
    port = os.getenv("POSTGRES_PORT", str(db_cfg.get("port", 5432)))
    dbname = os.getenv("POSTGRES_DB", db_cfg.get("dbname", "ai_attendance"))
    return f"postgresql://{user}:{pw}@{host}:{port}/{dbname}"


_engine = None
_SessionLocal = None


def get_engine(db_url: str = None):
    global _engine, _SessionLocal
    if _engine is None:
        url = db_url or get_db_url()
        _engine = create_engine(url, pool_pre_ping=True, pool_size=10, max_overflow=20)
        _SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=_engine)
    return _engine


def get_session() -> Session:
    global _SessionLocal
    if _SessionLocal is None:
        get_engine()
    return _SessionLocal()


def init_db(db_url: str = None):
    """
    1. Connect to PostgreSQL
    2. Enable the `vector` extension (pgvector)
    3. Create all tables (people, face_embeddings, attendance_events, daily_attendance)
    """
    engine = get_engine(db_url)
    with engine.connect() as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector;"))
        conn.commit()

    Base.metadata.create_all(bind=engine)
    print("✓ PostgreSQL + pgvector schema initialized successfully!")

