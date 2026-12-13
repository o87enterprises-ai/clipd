from datetime import datetime, timedelta

from app.config import settings
from app.models import Account, UsageEvent

TRIAL_DAYS = 30  # every paid plan starts with a free month (applied at Stripe checkout)

# Rolling windows. `price` is display-only: the real price lives in Stripe.
# `searches_per_day` caps fresh YouTube lookups (a discover request makes up to 2: videos and
# channels); cached results are free, so a typical day is about half this many new searches.
PLANS = {
    "free": {"label": "Free", "limit": 1, "window_days": 30, "per": "month", "price": 0, "searches_per_day": 6},
    "pro": {"label": "Pro", "limit": 1, "window_days": 7, "per": "week", "price": 0.99, "searches_per_day": 10},
    "premium": {"label": "Premium", "limit": 4, "window_days": 7, "per": "week", "price": 4.99, "searches_per_day": 20},
    "platinum": {"label": "Platinum", "limit": 7, "window_days": 7, "per": "week", "price": 9.99, "searches_per_day": 40},
}
PAID = ("pro", "premium", "platinum")


def get_account(db, account_id: str = "default") -> Account:
    acct = db.get(Account, account_id)
    if not acct:
        acct = Account(id=account_id, plan="free")
        db.add(acct)
        db.commit()
    return acct


def usage_info(db, account_id: str = "default") -> dict:
    if settings.clipd_mode != "hosted":
        return {"plan": "selfhost", "limit": None, "used": 0, "remaining": None, "resets": None}
    acct = get_account(db, account_id)
    plan = PLANS[acct.plan]
    since = datetime.utcnow() - timedelta(days=plan["window_days"])
    events = (db.query(UsageEvent).filter(UsageEvent.account_id == account_id, UsageEvent.ts >= since)
              .order_by(UsageEvent.ts).all())
    used = len(events)
    resets = events[0].ts + timedelta(days=plan["window_days"]) if events and used >= plan["limit"] else None
    return {"plan": acct.plan, "label": plan["label"], "limit": plan["limit"], "per": plan["per"],
            "used": used, "remaining": max(0, plan["limit"] - used),
            "resets": resets.isoformat() + "Z" if resets else None}


def can_generate(db, clip_id: str, account_id: str = "default") -> tuple[bool, dict]:
    info = usage_info(db, account_id)
    if info["limit"] is None:
        return True, info
    if db.query(UsageEvent).filter_by(clip_id=clip_id).first():
        return True, info  # regenerating an already-counted clip
    return info["remaining"] > 0, info


def record_usage(db, clip_id: str, account_id: str = "default"):
    if settings.clipd_mode != "hosted":
        return
    if not db.query(UsageEvent).filter_by(clip_id=clip_id).first():
        db.add(UsageEvent(account_id=account_id, clip_id=clip_id))
        db.commit()
