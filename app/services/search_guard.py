"""Cache YouTube searches in the database and rate limit fresh calls per account."""
import hashlib
import json
from datetime import datetime, timedelta

from fastapi import HTTPException
from sqlalchemy import func

from app.config import settings
from app.models import Account, SearchCache, SearchLog
from app.services.plans import PLANS

COST = {"videos": 101, "channels": 101}  # search.list (100) + the follow-up list call (1)


def _key(kind: str, parts: dict) -> str:
    raw = json.dumps([kind, parts], sort_keys=True, default=str)
    return hashlib.sha256(raw.encode()).hexdigest()


def _limit(msg: str, code: str, retry: int):
    raise HTTPException(429, {"code": code, "message": msg}, headers={"Retry-After": str(retry)})


def start_request(db, acct: Account):
    """Burst limit on every discover request (cached or not). Hosted accounts only."""
    if settings.clipd_mode != "hosted":
        return
    recent = db.query(SearchLog).filter(SearchLog.account_id == acct.id,
                                        SearchLog.ts >= datetime.utcnow() - timedelta(minutes=1)).count()
    if recent >= settings.search_burst_per_minute:
        _limit("Too many searches. Wait a minute and try again.", "rate_limited", 60)
    db.add(SearchLog(account_id=acct.id, units=0))
    db.commit()


def _check_fresh_allowed(db, acct: Account, cost: int):
    day_ago = datetime.utcnow() - timedelta(days=1)
    mine = db.query(SearchLog).filter(SearchLog.account_id == acct.id, SearchLog.ts >= day_ago,
                                      SearchLog.units > 0).count()
    cap = PLANS[acct.plan]["searches_per_day"]
    if mine >= cap:
        _limit(f"{PLANS[acct.plan]['label']} plan allows {cap} fresh YouTube lookups a day. "
               "Repeat searches are free, or upgrade for more.", "search_quota", 3600)
    spent = db.query(func.coalesce(func.sum(SearchLog.units), 0)).filter(SearchLog.ts >= day_ago).scalar()
    if spent + cost > settings.yt_daily_unit_budget:
        _limit("Search is at capacity for today. Try again later.", "capacity", 3600)


def cached_search(db, acct: Account, kind: str, query: str, parts: dict, fn):
    """Return stored results when fresh; otherwise check limits, call YouTube via fn(), store, return."""
    key = _key(kind, {"q": query, **parts})
    row = db.get(SearchCache, key)
    if row and datetime.utcnow() - row.created_at < timedelta(hours=settings.search_cache_hours):
        return json.loads(row.payload)
    if settings.clipd_mode == "hosted":
        _check_fresh_allowed(db, acct, COST[kind])
    result = fn()
    payload = json.dumps(result, ensure_ascii=False)
    if row:
        row.payload, row.created_at = payload, datetime.utcnow()
    else:
        db.add(SearchCache(key=key, kind=kind, query=query, payload=payload))
    db.add(SearchLog(account_id=acct.id, units=COST[kind]))
    db.commit()
    return result
