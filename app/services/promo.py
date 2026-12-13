"""Promo codes: redeeming one grants a complimentary plan (comped, so billing never touches it).

Codes are stored as SHA-256 hashes (case-insensitive), so a database leak doesn't reveal them.
"""
import hashlib
import time
from collections import defaultdict
from datetime import datetime

from fastapi import HTTPException

from app.models import Account, PromoCode
from app.services.plans import PLANS

_FAILS: dict[str, list[float]] = defaultdict(list)  # failed attempts per key (account or IP-less register), per process
LIVE = ("trialing", "active", "past_due")


def code_hash(code: str) -> str:
    return hashlib.sha256(code.strip().lower().encode()).hexdigest()


def create(db, code: str, plan: str = "platinum", max_uses: int = 1, expires_at: datetime | None = None,
           note: str = "") -> PromoCode:
    if plan not in PLANS or plan == "free":
        raise ValueError("plan must be a paid plan")
    if len(code.strip()) < 4:
        raise ValueError("code must be at least 4 characters")
    h = code_hash(code)
    p = db.query(PromoCode).filter_by(code_hash=h).first() or PromoCode(code_hash=h)
    p.plan, p.max_uses, p.expires_at, p.note = plan, max_uses, expires_at, note
    db.add(p)
    db.commit()
    return p


def _refuse(status: int, message: str):
    raise HTTPException(status, {"code": "promo", "message": message})


def check(db, code: str, key: str) -> PromoCode:
    """Validate a code without using it. `key` identifies the caller for attempt limiting."""
    now = time.time()
    _FAILS[key] = [t for t in _FAILS[key] if now - t < 900]
    _FAILS["*"] = [t for t in _FAILS["*"] if now - t < 900]  # everyone combined, against rotating emails
    if len(_FAILS[key]) >= 5 or len(_FAILS["*"]) >= 40:
        raise HTTPException(429, {"code": "promo", "message": "Too many attempts. Try again in 15 minutes."},
                            headers={"Retry-After": "900"})
    p = db.query(PromoCode).filter_by(code_hash=code_hash(code)).first() if code.strip() else None
    if not p or p.uses >= p.max_uses or (p.expires_at and p.expires_at < datetime.utcnow()):
        _FAILS[key].append(now)
        _FAILS["*"].append(now)
        _refuse(404, "That code isn't valid or has already been used.")
    return p


def redeem(db, acct: Account, code: str) -> PromoCode:
    if acct.plan_status in LIVE and acct.stripe_subscription_id and not acct.comped:
        _refuse(409, "You have an active subscription. Cancel it under Manage billing first, then redeem the code.")
    p = check(db, code, acct.id)
    if acct.comped and acct.plan == p.plan:
        _refuse(409, f"Your account already has the complimentary {PLANS[p.plan]['label']} plan.")
    # Atomic claim: two people racing for the last use can't both win.
    won = db.query(PromoCode).filter(PromoCode.id == p.id, PromoCode.uses < PromoCode.max_uses).update(
        {PromoCode.uses: PromoCode.uses + 1}, synchronize_session=False)
    if not won:
        db.rollback()
        _refuse(404, "That code isn't valid or has already been used.")
    acct.plan, acct.comped = p.plan, True
    db.commit()
    return p
