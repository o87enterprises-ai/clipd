from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.config import settings
from app.db import SessionLocal
from app.models import Account, LLMSettings
from app.routers.auth import public
from app.services import billing, keys, llm, plans, promo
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


class LLMBody(BaseModel):
    provider: str
    model: str = Field(min_length=1, max_length=120)
    api_key: str = Field("", max_length=400)  # blank keeps the saved one
    base_url: str = Field("", max_length=300)


def _llm_public(s: LLMSettings | None) -> dict:
    out = {"providers": list(llm.PROVIDERS), "saved": None}
    if s:  # the key itself never leaves the server
        out["saved"] = {"provider": s.provider, "model": s.model, "base_url": s.base_url, "has_key": bool(s.key_enc)}
    return out


@router.get("/account/llm")
def get_llm(acct: Account = Depends(current_account)):
    db = SessionLocal()
    try:
        return _llm_public(db.get(LLMSettings, acct.id))
    finally:
        db.close()


@router.put("/account/llm")
def set_llm(body: LLMBody, acct: Account = Depends(current_account)):
    base_url = body.base_url.strip() if body.provider == "custom" else ""
    try:
        llm.check_base_url(body.provider, base_url)
    except ValueError as e:
        raise HTTPException(422, str(e))
    db = SessionLocal()
    try:
        s = db.get(LLMSettings, acct.id) or LLMSettings(account_id=acct.id)
        key = body.api_key.strip()
        if not key and (s.provider, s.base_url) != (body.provider, base_url):
            s.key_enc = ""  # never send a saved key to a different endpoint
        if key:
            s.key_enc = llm.encrypt(key)
        if not s.key_enc and body.provider not in ("ollama", "custom"):
            raise HTTPException(422, "Enter your API key for this provider.")
        s.provider, s.model, s.base_url = body.provider, body.model.strip(), base_url
        db.add(s)
        db.commit()
        return _llm_public(s)
    finally:
        db.close()


@router.delete("/account/llm")
def delete_llm(acct: Account = Depends(current_account)):
    db = SessionLocal()
    try:
        db.query(LLMSettings).filter_by(account_id=acct.id).delete()
        db.commit()
        return _llm_public(None)
    finally:
        db.close()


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
