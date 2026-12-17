import uuid
from datetime import UTC, datetime

from sqlalchemy import DateTime, String, create_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

from .config import settings


def now() -> datetime:
    return datetime.now(UTC)


def uid(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex}"


class Base(DeclarativeBase):
    pass


class Record:
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


engine = create_engine(settings().database_url, pool_pre_ping=True, pool_size=8, max_overflow=8)
Session = sessionmaker(engine, expire_on_commit=False)
# Rate counters commit independently, including when the request rolls back.
# Avoid waiting for another slot in the pool already held by that request.
RateSession = sessionmaker(
    create_engine(settings().database_url, pool_pre_ping=True, pool_size=2, max_overflow=2, pool_timeout=5)
)


def session():
    with Session() as db:
        yield db
