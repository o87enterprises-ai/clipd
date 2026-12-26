"""Hosted work queue with tier priority, aging and hard compute limits.

Cloud Run bills only while a request runs, so jobs run inside POST /internal/tick (Cloud Scheduler
calls it every minute). Every job's wall time is metered; once the month's budget is spent, new
jobs are refused rather than letting the bill start.
"""
import logging
import time
from datetime import datetime, timedelta
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import func, update

from app.config import settings
from app.models import Account, Clip, Job, Reel, SourceVideo
from app.services.plans import PLANS, TRIAL_ANALYSES
from app.services.ytdl import Friendly, friendly_error

log = logging.getLogger("clipd.queue")

EST = {"analyze": 420, "generate": 120, "reel": 240}  # seconds reserved per job type until it finishes and is measured
ACTIVE = ("queued", "running")


def _refuse(code: int, kind: str, msg: str, retry: int = 3600):
    raise HTTPException(code, {"code": kind, "message": msg}, headers={"Retry-After": str(retry)})


def month_start(now: datetime | None = None) -> datetime:
    now = now or datetime.utcnow()
    return now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)


def used_seconds(db, account_id: str | None = None, now: datetime | None = None) -> float:
    """Wall seconds consumed this calendar month, counting running jobs as they go."""
    now = now or datetime.utcnow()
    q = db.query(Job).filter(Job.started_at >= month_start(now))
    if account_id:
        q = q.filter(Job.account_id == account_id)
    total = 0.0
    for j in q:
        total += j.seconds if j.finished_at else max(0.0, (now - j.started_at).total_seconds())
    return total


def reserved_seconds(db) -> int:
    return int(db.query(func.coalesce(func.sum(Job.est_seconds), 0)).filter(Job.status == "queued").scalar())


def account_cap(plan: str) -> int:
    return int(min(PLANS[plan]["compute_s_month"], settings.monthly_compute_budget_s * settings.max_account_budget_share))


def rank(job: Job, now: datetime) -> float:
    waited_min = (now - job.created_at).total_seconds() / 60
    return job.priority + waited_min / max(1, settings.queue_aging_minutes)


def _queued_sorted(db, now):
    jobs = db.query(Job).filter(Job.status == "queued").all()
    return sorted(jobs, key=lambda j: (-rank(j, now), j.created_at))


def job_dict(db, job: Job) -> dict:
    now = datetime.utcnow()
    d = {"id": str(job.id), "kind": job.kind, "ref": job.ref, "status": job.status, "error": job.error,
         "position": None, "eta_seconds": None, "created_at": job.created_at.isoformat() + "Z"}
    if job.status == "queued":
        order = _queued_sorted(db, now)
        ahead = []
        for j in order:
            if j.id == job.id:
                break
            ahead.append(j)
        running_left = sum(max(0, j.est_seconds - (now - j.started_at).total_seconds())
                           for j in db.query(Job).filter(Job.status == "running"))
        d["position"] = len(ahead) + 1
        d["eta_seconds"] = int(running_left + sum(j.est_seconds for j in ahead) + job.est_seconds)
    return d


def enqueue(db, acct: Account, kind: str, ref: str, payload: dict | None = None, duration_sec: int | None = None) -> dict:
    plan = PLANS[acct.plan]
    mine = db.query(Job).filter(Job.account_id == acct.id, Job.kind == kind, Job.ref == ref,
                                Job.status.in_(ACTIVE)).first()
    if mine:
        return job_dict(db, mine)  # already waiting: don't double-count
    active = db.query(Job).filter(Job.account_id == acct.id, Job.status.in_(ACTIVE)).count()
    if active >= plan["jobs_active"]:
        _refuse(429, "queue_limit", f"{plan['label']} allows {plan['jobs_active']} job"
                f"{'s' if plan['jobs_active'] > 1 else ''} in the queue at a time. Wait for one to finish.", 120)
    if kind == "analyze":
        if duration_sec and duration_sec > plan["max_source_min"] * 60:
            _refuse(422, "too_long", f"{plan['label']} can analyze videos up to {plan['max_source_min']} minutes.", 0)
        since = datetime.utcnow() - timedelta(days=30)
        n = db.query(Job).filter(Job.account_id == acct.id, Job.kind == "analyze", Job.created_at >= since,
                                 Job.status != "error").count()
        if acct.plan_status == "trialing" and not acct.comped and n >= TRIAL_ANALYSES:
            _refuse(429, "trial_limit", f"Your free trial includes {TRIAL_ANALYSES} video analysis. More unlock when the trial ends.", 86400)
        if n >= plan["analyses_month"]:
            _refuse(429, "analyses_limit", f"{plan['label']} includes {plan['analyses_month']} video "
                    f"analys{'es' if plan['analyses_month'] > 1 else 'is'} per month.", 86400)
    est = EST[kind]
    if used_seconds(db, acct.id) + est > account_cap(acct.plan):
        _refuse(429, "compute_cap", "You've used this month's processing allowance for your plan. "
                "It resets on the 1st, or upgrade for more.", 86400)
    if used_seconds(db) + reserved_seconds(db) + est > settings.monthly_compute_budget_s:
        _refuse(503, "capacity", "Clip'd is at capacity for this month. Processing resumes on the 1st.", 86400)
    job = Job(account_id=acct.id, kind=kind, ref=ref, payload=payload or {}, priority=plan["priority"], est_seconds=est)
    db.add(job)
    db.commit()
    return job_dict(db, job)


def _execute(db, job: Job):
    """Run one job. Raises on failure."""
    if job.kind == "analyze":
        from app.worker import analyze
        err = analyze(db, job.ref, job.account_id)
        if err:
            raise Friendly(err)
    elif job.kind == "generate":
        from app.routers.clips import run_generate
        try:
            run_generate(db, job.ref, job.account_id)
        except HTTPException as e:
            d = e.detail
            raise RuntimeError(d["message"] if isinstance(d, dict) else str(d))
    elif job.kind == "reel":
        from app.routers.reels import run_reel
        try:
            run_reel(db, job.ref, job.account_id)
        except HTTPException as e:
            d = e.detail
            raise RuntimeError(d["message"] if isinstance(d, dict) else str(d))
    else:
        raise RuntimeError(f"Unknown job kind {job.kind}")


def run_next(db) -> dict | None:
    """Claim and run the highest-ranked queued job. Returns a summary, or None when idle."""
    now = datetime.utcnow()
    for j in db.query(Job).filter(Job.status == "running",
                                  Job.started_at < now - timedelta(minutes=settings.stale_job_minutes)):
        j.status, j.error, j.finished_at = "error", "Timed out", now
        j.seconds = (now - j.started_at).total_seconds()
    db.commit()
    if db.query(Job).filter(Job.status == "running").count() >= settings.max_parallel_jobs:
        return None
    if used_seconds(db) >= settings.monthly_compute_budget_s:
        return {"paused": "monthly compute budget reached"}
    for job in _queued_sorted(db, now):
        got = db.execute(update(Job).where(Job.id == job.id, Job.status == "queued")
                         .values(status="running", started_at=datetime.utcnow()))
        db.commit()
        if got.rowcount != 1:
            continue  # another tick took it
        db.refresh(job)
        t0 = time.monotonic()
        try:
            _execute(db, job)
            job.status, job.error = "done", None
        except Exception as e:
            db.rollback()
            log.warning("job %s (%s) failed: %s", job.id, job.kind, str(e)[:800])  # raw text stays in the logs
            msg = e.detail if isinstance(e, HTTPException) and isinstance(e.detail, str) else friendly_error(e)
            job.status, job.error = "error", msg[:500]
            _fail_side_effects(db, job)
        job.seconds, job.finished_at = time.monotonic() - t0, datetime.utcnow()
        db.commit()
        return {"ran": str(job.id), "kind": job.kind, "status": job.status, "seconds": round(job.seconds, 1)}
    return None


def _fail_side_effects(db, job: Job):
    if job.kind == "reel":
        r = db.get(Reel, UUID(job.ref))
        if r:
            r.status, r.error = "error", job.error
    if job.kind == "analyze":
        s = db.query(SourceVideo).filter_by(youtube_id=job.ref).first()
        if s and s.status in ("queued", "analyzing"):
            s.status, s.error = "error", job.error
    db.commit()


def active_jobs(db, account_id: str) -> list[dict]:
    jobs = db.query(Job).filter(Job.account_id == account_id, Job.status.in_(ACTIVE)).order_by(Job.created_at).all()
    return [job_dict(db, j) for j in jobs]


def metrics(db) -> dict:
    now = datetime.utcnow()
    queued = db.query(Job).filter(Job.status == "queued").all()
    by_tier = {p: 0 for p in PLANS}
    for j in queued:
        by_tier[next(k for k, v in PLANS.items() if v["priority"] == j.priority)] += 1
    top = (db.query(Job.account_id, func.sum(Job.seconds)).filter(Job.started_at >= month_start(now))
           .group_by(Job.account_id).order_by(func.sum(Job.seconds).desc()).limit(5).all())
    emails = {a.id: a.email for a in db.query(Account).filter(Account.id.in_([t[0] for t in top]))} if top else {}
    return {
        "used_seconds": round(used_seconds(db, now=now)), "budget_seconds": settings.monthly_compute_budget_s,
        "reserved_seconds": reserved_seconds(db),
        "queued": len(queued), "running": db.query(Job).filter(Job.status == "running").count(),
        "queued_by_tier": by_tier,
        "jobs_this_month": db.query(Job).filter(Job.created_at >= month_start(now)).count(),
        "failed_this_month": db.query(Job).filter(Job.created_at >= month_start(now), Job.status == "error").count(),
        "top_accounts": [{"email": emails.get(a), "seconds": round(s or 0)} for a, s in top],
    }
