import re

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.config import settings

# Hosts hand out postgres:// or postgresql[+driver]:// URLs; we ship psycopg2, so normalise to it.
_url = re.sub(r"^postgres(ql)?(\+\w+)?://", "postgresql+psycopg2://", settings.database_url)
engine = create_engine(_url, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False)
