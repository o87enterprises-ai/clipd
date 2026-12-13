import json

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from app.config import settings
from app.db import SessionLocal
from app.models import Account
from app.services import billing
from app.services.auth import current_account

router = APIRouter(prefix="/billing", tags=["billing"])


class CheckoutBody(BaseModel):
    plan: str


@router.post("/checkout")
def checkout(body: CheckoutBody, acct: Account = Depends(current_account)):
    db = SessionLocal()
    try:
        return {"url": billing.checkout_url(db, db.merge(acct), body.plan)}
    finally:
        db.close()


@router.post("/portal")
def portal(acct: Account = Depends(current_account)):
    db = SessionLocal()
    try:
        return {"url": billing.portal_url(db, db.merge(acct))}
    finally:
        db.close()


@router.post("/webhook")
async def webhook(request: Request):
    """Stripe calls this; the signature proves it. Add it in the Stripe dashboard (see README)."""
    if not settings.stripe_webhook_secret:
        raise HTTPException(503, "Webhook secret not configured")
    payload = await request.body()
    try:
        import stripe
        stripe.Webhook.construct_event(payload, request.headers.get("stripe-signature", ""),
                                       settings.stripe_webhook_secret)
    except Exception:
        raise HTTPException(400, "Bad signature")
    db = SessionLocal()
    try:
        billing.handle_event(db, json.loads(payload))
    finally:
        db.close()
    return {"received": True}
