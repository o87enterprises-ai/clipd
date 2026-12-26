from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.config import settings
from app.db import SessionLocal
from app.models import AIKey, Account, YouTubeLink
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
            "can_publish": bool(acct) and (db.get(YouTubeLink, acct.id) is not None or (not hosted and keys.can_publish())),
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


MAX_KEYS = 8


class AIKeyBody(BaseModel):
    purpose: Literal["llm", "speech"]
    provider: str
    model: str = Field("", max_length=120)  # speech: only needed for a custom endpoint
    api_key: str = Field("", max_length=400)  # blank keeps the saved one
    base_url: str = Field("", max_length=300)


def _ai_public(db, account_id: str) -> dict:
    rows = db.query(AIKey).filter_by(account_id=account_id).order_by(AIKey.id)
    # the keys themselves never leave the server
    return {"providers": {"llm": list(llm.PROVIDERS), "speech": list(llm.SPEECH)},
            "saved": [{"id": r.id, "purpose": r.purpose, "provider": r.provider, "model": r.model,
                       "base_url": r.base_url, "has_key": bool(r.key_enc)} for r in rows]}


@router.get("/account/ai")
def get_ai(acct: Account = Depends(current_account)):
    db = SessionLocal()
    try:
        return _ai_public(db, acct.id)
    finally:
        db.close()


@router.put("/account/ai")
def set_ai(body: AIKeyBody, acct: Account = Depends(current_account)):
    """One speech key; several scoring keys, one per provider, tried in the order added."""
    base_url = body.base_url.strip() if body.provider == "custom" else ""
    model = body.model.strip()
    if body.purpose == "speech":
        if body.provider not in llm.SPEECH:
            raise HTTPException(422, "That provider has no speech-to-text.")
        model = llm.SPEECH[body.provider] or model
    if not model:
        raise HTTPException(422, "Enter the model ID.")
    try:
        llm.check_base_url(body.provider, base_url)
    except ValueError as e:
        raise HTTPException(422, str(e))
    db = SessionLocal()
    try:
        rows = db.query(AIKey).filter_by(account_id=acct.id).order_by(AIKey.id).all()
        same = [r for r in rows if r.purpose == body.purpose and
                (body.purpose == "speech" or r.provider == body.provider)]
        row = same[0] if same else AIKey(account_id=acct.id, purpose=body.purpose)
        if not same and len(rows) >= MAX_KEYS:
            raise HTTPException(422, f"You can save at most {MAX_KEYS} keys.")
        key = body.api_key.strip()
        if not key and (row.provider, row.base_url) != (body.provider, base_url):
            row.key_enc = ""  # never send a saved key to a different endpoint
        if key:
            row.key_enc = llm.encrypt(key)
        if not row.key_enc and body.provider not in ("ollama", "custom"):
            raise HTTPException(422, "Enter your API key for this provider.")
        row.provider, row.model, row.base_url = body.provider, model, base_url
        db.add(row)
        db.commit()
        return _ai_public(db, acct.id)
    finally:
        db.close()


@router.delete("/account/ai/{key_id}")
def delete_ai(key_id: int, acct: Account = Depends(current_account)):
    db = SessionLocal()
    try:
        db.query(AIKey).filter_by(id=key_id, account_id=acct.id).delete()
        db.commit()
        return _ai_public(db, acct.id)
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
