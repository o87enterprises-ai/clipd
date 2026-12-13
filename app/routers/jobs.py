from fastapi import APIRouter, Depends, Header, HTTPException

import hmac

from app.config import settings
from app.db import SessionLocal
from app.models import Account
from app.services import queue
from app.services.auth import current_account

router = APIRouter(tags=["jobs"])


@router.get("/jobs")
def my_jobs(acct: Account = Depends(current_account)):
    """Your queued and running jobs, with queue position and an estimated wait."""
    db = SessionLocal()
    try:
        return queue.active_jobs(db, acct.id)
    finally:
        db.close()


@router.get("/jobs/{job_id}")
def job(job_id: str, acct: Account = Depends(current_account)):
    from uuid import UUID

    from app.models import Job
    db = SessionLocal()
    try:
        j = db.get(Job, UUID(job_id))
        if not j or j.account_id != acct.id:
            raise HTTPException(404, "No such job")
        return queue.job_dict(db, j)
    finally:
        db.close()


@router.post("/internal/tick")
def tick(x_cron_secret: str = Header(default="")):
    """Cloud Scheduler calls this every minute; it runs the next job inside the request so the
    server is only billed while work is happening."""
    if not settings.cron_secret or not hmac.compare_digest(x_cron_secret, settings.cron_secret):
        raise HTTPException(403, "Forbidden")
    db = SessionLocal()
    try:
        return queue.run_next(db) or {"idle": True}
    finally:
        db.close()
