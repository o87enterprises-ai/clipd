"""Password hashing and signed login tokens (stdlib only)."""
import base64
import hashlib
import hmac
import json
import os
import re
import time
import uuid

from fastapi import Depends, Header, HTTPException, Request

from app.config import settings
from app.db import SessionLocal
from app.models import Account

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def hash_password(pw: str) -> str:
    salt = os.urandom(16)
    h = hashlib.scrypt(pw.encode(), salt=salt, n=2**14, r=8, p=1, dklen=32)
    return f"scrypt${salt.hex()}${h.hex()}"


def verify_password(pw: str, stored: str | None) -> bool:
    try:
        _, salt, h = (stored or "").split("$")
        calc = hashlib.scrypt(pw.encode(), salt=bytes.fromhex(salt), n=2**14, r=8, p=1, dklen=32)
        return hmac.compare_digest(calc.hex(), h)
    except ValueError:
        return False


def _key() -> bytes:
    if not settings.secret_key or len(settings.secret_key) < 24:
        raise RuntimeError("SECRET_KEY (24+ chars) is required in hosted mode")
    return settings.secret_key.encode()


def make_token(account_id: str) -> str:
    body = base64.urlsafe_b64encode(json.dumps(
        {"sub": account_id, "exp": int(time.time()) + settings.token_days * 86400}).encode()).decode().rstrip("=")
    sig = hmac.new(_key(), body.encode(), hashlib.sha256).hexdigest()
    return f"{body}.{sig}"


def read_token(token: str) -> str | None:
    try:
        body, sig = token.rsplit(".", 1)
        good = hmac.new(_key(), body.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, good):
            return None
        data = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
        return data["sub"] if data["exp"] > time.time() else None
    except (ValueError, KeyError):
        return None


def new_account_id() -> str:
    return uuid.uuid4().hex


def create_user(db, email: str, password: str, plan: str = "free", comped: bool = False,
                is_admin: bool = False) -> Account:
    email = email.strip().lower()
    acct = db.query(Account).filter_by(email=email).first()
    if not acct:
        acct = Account(id=new_account_id(), email=email)
        db.add(acct)
    acct.password_hash = hash_password(password)
    acct.plan, acct.comped, acct.is_admin = plan, comped, is_admin
    db.commit()
    return acct


def optional_account(request: Request, authorization: str | None = Header(default=None)):
    """Self-host: the single local account. Hosted: whoever the bearer token names, else None.

    <video> tags can't send headers, so the video endpoint alone also accepts ?token=.
    """
    db = SessionLocal()
    try:
        if settings.clipd_mode != "hosted":
            from app.services.plans import get_account
            return get_account(db)
        token = None
        if authorization and authorization.lower().startswith("bearer "):
            token = authorization[7:].strip()
        elif request.url.path.endswith("/video"):
            token = request.query_params.get("token")
        aid = read_token(token) if token else None
        return db.get(Account, aid) if aid else None
    finally:
        db.close()


def current_account(acct: Account | None = Depends(optional_account)) -> Account:
    if acct is None:
        raise HTTPException(401, {"code": "auth_required", "message": "Sign in to continue"})
    return acct


def admin_account(acct: Account = Depends(current_account)) -> Account:
    if not acct.is_admin:
        raise HTTPException(403, "Admins only")
    return acct
