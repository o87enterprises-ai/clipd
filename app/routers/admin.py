from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.db import SessionLocal
from app.models import Account
from app.routers.auth import public
from app.services.auth import admin_account
from app.services.plans import PLANS

router = APIRouter(prefix="/admin", tags=["admin"], dependencies=[Depends(admin_account)])


@router.get("/users")
def users():
    db = SessionLocal()
    try:
        return [{"id": a.id, **public(a)} for a in db.query(Account).order_by(Account.created_at).all()
                if a.email]
    finally:
        db.close()


class Patch(BaseModel):
    plan: str | None = None
    comped: bool | None = None
    is_admin: bool | None = None


@router.put("/users/{account_id}")
def update_user(account_id: str, body: Patch):
    """Grant a complimentary plan (comped accounts are never changed by billing)."""
    if body.plan is not None and body.plan not in PLANS:
        raise HTTPException(422, "Unknown plan")
    db = SessionLocal()
    try:
        a = db.get(Account, account_id)
        if not a:
            raise HTTPException(404, "No such account")
        for k, v in body.model_dump(exclude_none=True).items():
            setattr(a, k, v)
        db.commit()
        return {"id": a.id, **public(a)}
    finally:
        db.close()
