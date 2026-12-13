from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import func

from app.config import settings
from app.db import SessionLocal
from app.models import Account, Job, SearchLog, SourceVideo
from app.routers.auth import public
from app.services import queue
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


STRIPE_PCT, STRIPE_FIXED = 0.029, 0.30   # standard US card fee, per charge
WHISPER_USD_PER_MIN = 0.006              # OpenAI transcription price


def build_metrics(db) -> dict:
    """Everything the admin meter shows. Income is estimated from plans, not read from Stripe."""
    now = datetime.utcnow()
    accounts = [a for a in db.query(Account).all() if a.email]
    by_plan = {p: {"accounts": 0, "paying": 0, "trialing": 0, "comped": 0} for p in PLANS}
    gross = pending = fees = 0.0
    for a in accounts:
        row = by_plan[a.plan]
        row["accounts"] += 1
        price = PLANS[a.plan]["price"]
        if a.comped:
            row["comped"] += 1
        elif a.plan_status == "active" and price:
            row["paying"] += 1
            gross += price
            fees += price * STRIPE_PCT + STRIPE_FIXED
        elif a.plan_status == "trialing" and price:
            row["trialing"] += 1
            pending += price
    q = queue.metrics(db)
    month = queue.month_start(now)
    done = db.query(Job).filter(Job.kind == "analyze", Job.status == "done", Job.started_at >= month).all()
    minutes = 0.0
    for j in done:
        s = db.query(SourceVideo).filter_by(youtube_id=j.ref).first()
        minutes += (s.duration_sec or 0) / 60 if s else 0
    openai = 0.0 if settings.llm_base_url else round(minutes * WHISPER_USD_PER_MIN, 2)  # custom endpoint (Groq free tier) = $0
    day_ago = now - timedelta(days=1)
    yt_units = int(db.query(func.coalesce(func.sum(SearchLog.units), 0)).filter(SearchLog.ts >= day_ago).scalar())
    return {
        "generated_at": now.isoformat() + "Z",
        "accounts": len(accounts), "by_plan": by_plan,
        "income": {"mrr_gross": round(gross, 2), "stripe_fees_est": round(fees, 2),
                   "mrr_net": round(gross - fees, 2), "pending_after_trials": round(pending, 2),
                   "openai_cost_month": openai, "left_after_openai": round(gross - fees - openai, 2)},
        "compute": q,
        "youtube": {"units_24h": yt_units, "budget": settings.yt_daily_unit_budget,
                    "searches_24h": db.query(SearchLog).filter(SearchLog.ts >= day_ago, SearchLog.units > 0).count()},
    }


@router.get("/metrics")
def metrics():
    db = SessionLocal()
    try:
        return build_metrics(db)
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
