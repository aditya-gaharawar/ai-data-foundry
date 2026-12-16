"""Shared tenant-aware reads, response projection and transactional request handling."""

import hashlib
import hmac
import time
from datetime import datetime
from typing import Annotated

from fastapi import Depends, Request
from fastapi.responses import JSONResponse
from sqlalchemy import select, text, tuple_
from sqlalchemy.orm import Session as DBSession

from .config import settings
from .db import session, uid
from .errors import Problem
from .models import Audit, Dataset, Evaluation, Idempotency, Run, Version
from .security import Principal, canonical, principal, read_token, signed_token

DB = Annotated[DBSession, Depends(session)]
Auth = Annotated[Principal, Depends(principal)]


def get(db: DBSession, cls, identifier: str, org: str, *, include_erased=False):
    query = select(cls).where(cls.id == identifier, cls.organization_id == org)
    if cls is Dataset and db.info.get("mutation"):
        query = query.with_for_update().execution_options(populate_existing=True)
    record = db.scalar(query)
    if not record:
        raise Problem(404, "NOT_FOUND", "Resource not found.")
    from .policies import enforce_resource

    enforce_resource(db, record, include_erased=include_erased)
    return record


def audit(db: DBSession, p: Principal, request: Request, action: str, resource: str):
    db.add(
        Audit(
            id=uid("aud"),
            organization_id=p.organization_id,
            actor_id=p.key_id or p.user_id,
            action=action,
            resource_id=resource,
            request_id=request.state.request_id,
        )
    )


def public(record) -> dict:
    fields = [column.key for column in record.__table__.columns]
    hidden = {
        "password_hash",
        "secret_hash",
        "secret_encrypted",
        "multipart_id",
        "object_key",
        "object_version",
        "lease_secret_hash",
    }
    value = {key: getattr(record, key) for key in fields if key not in hidden}
    for key, item in list(value.items()):
        if hasattr(item, "isoformat"):
            value[key] = item.isoformat()
    if isinstance(record, Dataset):
        value["schema"] = value.pop("sample_schema")
    if isinstance(record, Run):
        value.update(
            spent_usd=record.spent_micro / 1e6,
            reserved_usd=record.reserved_micro / 1e6,
            max_budget_usd=record.max_budget_micro / 1e6,
            status_url=f"/v1/runs/{record.id}",
        )
    return value


def page(db: DBSession, cls, p: Principal, limit: int = 25, cursor: str | None = None, extra=()) -> dict:
    from .policies import visible_condition

    query = select(cls).where(cls.organization_id == p.organization_id, visible_condition(cls, p), *extra)
    if cursor:
        value = read_token(cursor)
        if value.get("org") != p.organization_id or value.get("entity") != cls.__tablename__:
            raise Problem(404, "INVALID_CURSOR", "Cursor not found.")
        try:
            stamp = datetime.fromisoformat(value["created_at"])
            if stamp.tzinfo is None:
                raise ValueError
        except (KeyError, TypeError, ValueError):
            raise Problem(
                422, "INVALID_CURSOR", "Refresh the list to obtain a current pagination cursor."
            ) from None
        query = query.where(tuple_(cls.created_at, cls.id) < tuple_(stamp, value["last"]))
    rows = db.scalars(query.order_by(cls.created_at.desc(), cls.id.desc()).limit(limit + 1)).all()
    more = len(rows) > limit
    rows = rows[:limit]
    token = (
        signed_token(
            {
                "org": p.organization_id,
                "entity": cls.__tablename__,
                "last": rows[-1].id,
                "created_at": rows[-1].created_at.isoformat(),
                "exp": int(time.time()) + 86400,
            }
        )
        if more
        else None
    )
    return {"items": [public(row) for row in rows], "next_cursor": token}


def replay(db: DBSession, p: Principal, request: Request, payload: dict) -> JSONResponse | None:
    key = request.headers.get("idempotency-key", "")
    if not key or len(key) > 128:
        raise Problem(422, "IDEMPOTENCY_KEY_REQUIRED", "Provide an Idempotency-Key of 1–128 characters.")
    operation = request.method + " " + request.url.path
    lock = int.from_bytes(
        hashlib.sha256(f"{p.organization_id}:{p.key_id or p.user_id}:{operation}:{key}".encode()).digest()[
            :8
        ],
        signed=True,
    )
    db.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": lock})
    identity = {
        "organization_id": p.organization_id,
        "actor_id": p.key_id or p.user_id,
        "operation": operation,
        "key": key,
    }
    record = db.get(Idempotency, identity)
    try:
        request.state.idempotency = (
            identity,
            hmac.new(settings().app_secret.encode(), canonical(payload), "sha256").hexdigest(),
        )
    except (ValueError, TypeError, RecursionError):
        raise Problem(
            422, "INVALID_JSON", "Use finite JSON values within supported nesting limits."
        ) from None
    if record:
        if record.request_hash != request.state.idempotency[1]:
            raise Problem(409, "IDEMPOTENCY_CONFLICT", "This key was already used with another payload.")
        # Idempotency preserves a result, never a past permission. Re-read the
        # current dataset policy even for responses recorded by older releases.
        value = record.response
        if operation == "POST /v1/datasets":
            get(db, Dataset, value["id"], p.organization_id)
        elif value.get("dataset_id"):
            governance = operation.startswith("POST /v1/governance/")
            get(db, Dataset, value["dataset_id"], p.organization_id, include_erased=governance)
        elif value.get("version_id"):
            get(db, Version, value["version_id"], p.organization_id)
        elif value.get("evaluation_id"):
            get(db, Evaluation, value["evaluation_id"], p.organization_id)
        return JSONResponse(status_code=record.status_code, content=value)
    return None


def commit(db: DBSession, request: Request, value: dict, status: int = 201, stored=None) -> JSONResponse:
    identity, request_hash = request.state.idempotency
    db.add(
        Idempotency(
            **identity,
            request_hash=request_hash,
            response=value if stored is None else stored,
            status_code=status,
        )
    )
    db.commit()
    return JSONResponse(status_code=status, content=value)
