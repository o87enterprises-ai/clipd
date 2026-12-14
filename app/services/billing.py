"""Stripe subscriptions: checkout with a 30-day trial, customer portal, webhook-driven plan changes."""
from datetime import datetime

from fastapi import HTTPException

from app.config import settings
from app.models import Account
from app.services.plans import PAID, TRIAL_DAYS

LIVE = ("trialing", "active", "past_due")
ENDED = ("canceled", "unpaid", "incomplete_expired")


def price_ids() -> dict[str, str]:
    return {"pro": settings.stripe_price_pro, "premium": settings.stripe_price_premium,
            "platinum": settings.stripe_price_platinum}


def enabled() -> bool:
    return bool(settings.stripe_secret_key and all(price_ids().values()))


def _stripe():
    if not enabled():
        raise HTTPException(503, {"code": "billing_off", "message": "Billing isn't configured yet"})
    import stripe
    stripe.api_key = settings.stripe_secret_key
    return stripe


def plan_for_price(price_id: str) -> str | None:
    return next((p for p, i in price_ids().items() if i and i == price_id), None)


def _customer(stripe, db, acct: Account) -> str:
    if not acct.stripe_customer_id:
        c = stripe.Customer.create(email=acct.email, metadata={"account_id": acct.id})
        acct.stripe_customer_id = c["id"]
        db.commit()
    return acct.stripe_customer_id


def checkout_url(db, acct: Account, plan: str) -> str:
    if plan not in PAID:
        raise HTTPException(422, "Pick pro, premium or platinum")
    if acct.comped:
        raise HTTPException(400, "Your plan is complimentary; nothing to pay")
    if acct.stripe_subscription_id and acct.plan_status in LIVE:
        raise HTTPException(409, {"code": "has_subscription", "message": "Use Manage billing to change plans"})
    stripe = _stripe()
    sub_data = {"metadata": {"account_id": acct.id, "plan": plan}}
    if not acct.stripe_subscription_id:  # one free month per account, ever
        sub_data["trial_period_days"] = TRIAL_DAYS
    s = stripe.checkout.Session.create(
        mode="subscription", customer=_customer(stripe, db, acct), client_reference_id=acct.id,
        line_items=[{"price": price_ids()[plan], "quantity": 1}], subscription_data=sub_data,
        success_url=f"{settings.app_url}/app/?billing=success", cancel_url=f"{settings.app_url}/app/?billing=cancel",
        allow_promotion_codes=True)
    return s["url"]


def portal_url(db, acct: Account) -> str:
    stripe = _stripe()
    if not acct.stripe_customer_id:
        raise HTTPException(409, "No billing history yet")
    return stripe.billing_portal.Session.create(customer=acct.stripe_customer_id, return_url=f"{settings.app_url}/app/")["url"]


def apply_subscription(db, sub: dict) -> Account | None:
    """Set the account's plan from a Stripe subscription object. Idempotent."""
    meta = sub.get("metadata") or {}
    acct = db.get(Account, meta["account_id"]) if meta.get("account_id") else None
    if not acct:
        acct = db.query(Account).filter_by(stripe_customer_id=sub.get("customer")).first()
    if not acct or acct.comped:
        return acct
    status = sub.get("status")
    items = (sub.get("items") or {}).get("data") or [{}]
    plan = plan_for_price((items[0].get("price") or {}).get("id", "")) or meta.get("plan")
    acct.stripe_customer_id = acct.stripe_customer_id or sub.get("customer")
    acct.stripe_subscription_id, acct.plan_status = sub.get("id"), status
    acct.trial_end = datetime.utcfromtimestamp(sub["trial_end"]) if sub.get("trial_end") else None
    if status in LIVE and plan in PAID:
        acct.plan = plan
    elif status in ENDED:
        acct.plan = "free"
    db.commit()
    return acct


def handle_event(db, event: dict):
    if event.get("type", "").startswith("customer.subscription."):
        apply_subscription(db, event["data"]["object"])
