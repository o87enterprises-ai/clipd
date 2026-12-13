from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.config import settings
from app.db import SessionLocal
from app.models import Account
from app.routers.auth import public
from app.services import billing, keys, plans, promo
from app.services.auth import current_account, optional_account

router = APIRouter(tags=["account"])


@router.get("/config")
def config(acct: Account | None = Depends(optional_account)):
    """Public. Hosted visitors who aren't signed in get authenticated=false and no usage."""
    db = SessionLocal()
    try:
        hosted = settings.clipd_mode == "hosted"
        return {
            "mode": settings.clipd_mode,
            "needs_key": not hosted and keys.needs_key(),
            "can_publish": keys.can_publish(),
            "dry_run": settings.clipd_dry_run,
            "authenticated": acct is not None,
            "account": public(acct) if hosted and acct else None,
            "usage": plans.usage_info(db, acct.id) if acct else None,
            "plans": plans.PLANS,
            "trial_days": plans.TRIAL_DAYS,
            "billing": hosted and billing.enabled(),
            "signup": hosted and settings.allow_signup,
        }
    finally:
        db.close()


class KeyBody(BaseModel):
    api_key: str


@router.post("/config/api-key")
def set_api_key(body: KeyBody):
    """Self-host only: store the user's own YouTube Data API key."""
    if settings.clipd_mode == "hosted":
        raise HTTPException(403, "Hosted instances use the service's own key")
    if len(body.api_key.strip()) < 20:
        raise HTTPException(422, "That doesn't look like a YouTube API key")
    keys.save_api_key(body.api_key)
    return {"saved": True}


class PlanBody(BaseModel):
    plan: str


@router.put("/account/plan")
def set_plan(body: PlanBody, acct: Account = Depends(current_account)):
    """Dev-only plan switch (dry run). Real plan changes come from Stripe or an admin."""
    if not settings.clipd_dry_run or settings.clipd_mode == "hosted":
        raise HTTPException(403, "Plan changes come from billing")
    if body.plan not in plans.PLANS:
        raise HTTPException(422, "Unknown plan")
    db = SessionLocal()
    try:
        plans.get_account(db, acct.id).plan = body.plan
        db.commit()
        return plans.usage_info(db, acct.id)
    finally:
        db.close()


class PromoBody(BaseModel):
    code: str


@router.post("/account/promo")
def redeem_promo(body: PromoBody, acct: Account = Depends(current_account)):
    """Hosted: redeem a promo code for a complimentary plan."""
    if settings.clipd_mode != "hosted":
        raise HTTPException(404, "Promo codes only exist on hosted instances")
    db = SessionLocal()
    try:
        p = promo.redeem(db, db.get(Account, acct.id), body.code)
        return {"plan": p.plan, "label": plans.PLANS[p.plan]["label"]}
    finally:
        db.close()
