from datetime import datetime, timedelta

from app.config import settings
from app.models import Account, UsageEvent

TRIAL_DAYS = 30  # every paid plan starts with a free month (applied at Stripe checkout)
TRIAL_ANALYSES = 1  # the free month is a taste, not a free ride: transcription costs real money

# Rolling windows. `price` is display-only: the real price lives in Stripe.
# `searches_per_day` caps fresh YouTube lookups (a discover request makes up to 2: videos and
# channels); cached results are free, so a typical day is about half this many new searches.
# Queue/compute limits protect the free hosting tier and the OpenAI bill:
#   priority          queue rank (higher is served first)
#   jobs_active       queued + running jobs per account at once
#   analyses_month    video analyses per rolling 30 days (each one pays for Whisper)
#   max_source_min    longest source video that can be analyzed
#   compute_s_month   wall-clock seconds of server time per calendar month
PLANS = {
    "free": {"label": "Free", "limit": 1, "window_days": 30, "per": "month", "price": 0, "searches_per_day": 6,
             "priority": 0, "jobs_active": 1, "analyses_month": 1, "max_source_min": 30, "compute_s_month": 900},
    "pro": {"label": "Pro", "limit": 2, "window_days": 7, "per": "week", "price": 2.99, "searches_per_day": 10,
            "priority": 1, "jobs_active": 1, "analyses_month": 3, "max_source_min": 45, "compute_s_month": 3000},
    "premium": {"label": "Premium", "limit": 6, "window_days": 7, "per": "week", "price": 7.99, "searches_per_day": 20,
                "priority": 2, "jobs_active": 2, "analyses_month": 8, "max_source_min": 90, "compute_s_month": 8000},
    "platinum": {"label": "Platinum", "limit": 12, "window_days": 7, "per": "week", "price": 14.99, "searches_per_day": 40,
                 "priority": 3, "jobs_active": 2, "analyses_month": 16, "max_source_min": 90, "compute_s_month": 15000},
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
