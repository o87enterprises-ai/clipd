import time
from collections import defaultdict

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.config import settings
from app.db import SessionLocal
from app.models import Account
from app.services import auth as svc
from app.services import promo
from app.services.auth import current_account

router = APIRouter(prefix="/auth", tags=["auth"])
_FAILS: dict[str, list[float]] = defaultdict(list)  # per-email login failures (per process)


class Creds(BaseModel):
    email: str
    password: str
    promo: str = ""  # optional promo code, honoured at sign-up


def public(a: Account) -> dict:
    return {"email": a.email, "plan": a.plan, "is_admin": bool(a.is_admin), "comped": bool(a.comped),
            "status": a.plan_status, "trial_end": a.trial_end.isoformat() + "Z" if a.trial_end else None,
            "has_billing": bool(a.stripe_customer_id)}


def _hosted():
    if settings.clipd_mode != "hosted":
        raise HTTPException(404, "Accounts only exist on hosted instances")


@router.post("/register")
def register(body: Creds):
    _hosted()
    if not settings.allow_signup:
        raise HTTPException(403, "Sign-ups are closed")
    email = body.email.strip().lower()
    if not svc.EMAIL_RE.match(email) or len(email) > 255:
        raise HTTPException(422, "Enter a valid email")
    if len(body.password) < 10:
        raise HTTPException(422, "Password must be at least 10 characters")
    db = SessionLocal()
    try:
        if db.query(Account).filter_by(email=email).first():
            raise HTTPException(409, "That email is already registered")
        if body.promo.strip():
            promo.check(db, body.promo, "reg:" + email)  # reject a bad code before creating the account
        a = svc.create_user(db, email, body.password)
        if body.promo.strip():
            promo.redeem(db, a, body.promo)
        return {"token": svc.make_token(a.id), "account": public(a)}
    finally:
        db.close()


@router.post("/login")
def login(body: Creds):
    _hosted()
    email = body.email.strip().lower()
    now = time.time()
    _FAILS[email] = [t for t in _FAILS[email] if now - t < 900]
    if len(_FAILS[email]) >= 8:
        raise HTTPException(429, "Too many attempts. Try again in 15 minutes.", headers={"Retry-After": "900"})
    db = SessionLocal()
    try:
        a = db.query(Account).filter_by(email=email).first()
        if not a or not svc.verify_password(body.password, a.password_hash):
            _FAILS[email].append(now)
            raise HTTPException(401, "Wrong email or password")
        _FAILS.pop(email, None)
        return {"token": svc.make_token(a.id), "account": public(a)}
    finally:
        db.close()


@router.get("/me")
def me(acct: Account = Depends(current_account)):
    return public(acct)
