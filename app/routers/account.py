from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.config import settings
from app.db import SessionLocal
from app.services import keys, plans

router = APIRouter(tags=["account"])


@router.get("/config")
def config():
    db = SessionLocal()
    try:
        return {
            "mode": settings.clipd_mode,
            "needs_key": settings.clipd_mode != "hosted" and keys.needs_key(),
            "can_publish": keys.can_publish(),
            "dry_run": settings.clipd_dry_run,
            "usage": plans.usage_info(db),
            "plans": plans.PLANS,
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
def set_plan(body: PlanBody):
    """Dev-only plan switch. Real plan changes must come from the billing provider's webhook."""
    if not settings.clipd_dry_run:
        raise HTTPException(403, "Plan changes come from billing")
    if body.plan not in plans.PLANS:
        raise HTTPException(422, "Unknown plan")
    db = SessionLocal()
    try:
        plans.get_account(db).plan = body.plan
        db.commit()
        return plans.usage_info(db)
    finally:
        db.close()
