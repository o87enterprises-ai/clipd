from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from googleapiclient.errors import HttpError
from pydantic import BaseModel

from app.config import settings
from app.db import SessionLocal
from app.models import Account, SourceVideo
from app.services import llm, queue
from app.services.auth import current_account
from app.services.keys import MissingKeyError
from app.services.search_guard import cached_search, start_request
from app.services.youtube import search_channels, search_videos
from app.worker import analyze_source

router = APIRouter(tags=["discover"])


class SearchRequest(BaseModel):
    query: str
    order: str = "viewCount"  # viewCount | relevance | date | rating
    duration: str = "long"    # long (>20m) | medium (4-20m) | any
    cc_only: bool = False
    channel_id: str | None = None


class VideoPick(BaseModel):
    youtube_id: str
    title: str
    channel: str
    channel_id: str
    duration_sec: int
    view_count: int = 0
    thumbnail: str | None = None
    url: str


def _yt_error(e: Exception):
    if isinstance(e, MissingKeyError):
        raise HTTPException(400, {"code": "missing_key", "message": str(e)})
    if isinstance(e, HttpError):
        raise HTTPException(502, {"code": "youtube_error", "message": f"YouTube API: {e._get_reason()}"})
    raise e


@router.post("/discover/search")
def discover(req: SearchRequest, acct: Account = Depends(current_account)):
    """Topic/keyword search -> matching videos (embeddable only) and channels.

    Results are cached in the database and fresh YouTube calls are rate limited per account.
    """
    q = " ".join(req.query.lower().split())
    db = SessionLocal()
    try:
        start_request(db, acct)
        videos = cached_search(db, acct, "videos", q,
                               dict(order=req.order, cc=req.cc_only, duration=req.duration, channel=req.channel_id),
                               lambda: search_videos(req.query, req.order, req.cc_only, req.duration, req.channel_id))
        channels = [] if req.channel_id else cached_search(db, acct, "channels", q, {}, lambda: search_channels(req.query))
    except HTTPException:
        raise
    except Exception as e:
        _yt_error(e)
    finally:
        db.close()
    return {"videos": videos, "channels": channels}


@router.post("/sources/select")
def select_sources(picks: list[VideoPick]):
    db = SessionLocal()
    try:
        added = 0
        for p in picks:
            if not db.query(SourceVideo).filter_by(youtube_id=p.youtube_id).first():
                db.add(SourceVideo(**p.model_dump(), status="selected"))
                added += 1
        db.commit()
        return {"added": added}
    finally:
        db.close()


@router.get("/sources")
def list_sources():
    db = SessionLocal()
    try:
        return [s.to_dict() for s in db.query(SourceVideo).order_by(SourceVideo.discovered_at.desc()).all()]
    finally:
        db.close()


@router.post("/sources/{source_id}/analyze")
def analyze(source_id: str, background: BackgroundTasks, acct: Account = Depends(current_account)):
    """Find the most viral segments (replay heatmap + transcript scoring).

    Self-host runs it in the background. Hosted adds it to the priority queue, which has hard
    per-plan limits on video length, analyses per month and processing time.
    """
    db = SessionLocal()
    try:
        s = db.get(SourceVideo, UUID(source_id))
        if not s:
            raise HTTPException(404, "Source not found")
        if s.status in ("analyzing", "queued"):
            raise HTTPException(409, "Already analyzing")
        yid = s.youtube_id
        llm.require(db, acct.id)
        if settings.clipd_mode == "hosted":
            job = queue.enqueue(db, acct, "analyze", yid, duration_sec=s.duration_sec)
            s.status, s.error = "queued", None
            db.commit()
            return {"status": "queued", "job": job}
        s.status, s.error = "analyzing", None
        db.commit()
    finally:
        db.close()
    background.add_task(analyze_source.delay, yid, acct.id)
    return {"status": "analyzing"}


@router.delete("/sources/{source_id}")
def remove_source(source_id: str):
    db = SessionLocal()
    try:
        s = db.get(SourceVideo, UUID(source_id))
        if not s:
            raise HTTPException(404, "Source not found")
        if any(c.status in ("generated", "uploaded") for c in s.clips):
            raise HTTPException(409, "Has generated clips; reject them first")
        for c in list(s.clips):
            db.delete(c)
        db.delete(s)
        db.commit()
        return {"deleted": True}
    finally:
        db.close()
