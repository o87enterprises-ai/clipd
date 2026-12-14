import json
import logging
import os
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from app.config import settings
from app.db import SessionLocal
from app.models import Account, Clip
from app.services import plans, queue
from app.services.auth import current_account
from app.services.brand import ensure_brand
from app.services.credits import build_credits
from app.services.music import fetch_audio
from app.services.youtube import download_section
from app.services.video import generate_short
from app.services.ytdl import friendly_error

log = logging.getLogger("clipd.clips")
router = APIRouter(prefix="/clips", tags=["clips"])


def _get(db, clip_id: str) -> Clip:
    clip = db.get(Clip, UUID(clip_id))
    if not clip:
        raise HTTPException(404, "Clip not found")
    return clip


class SegmentApproval(BaseModel):
    start_sec: float | None = None
    end_sec: float | None = None


@router.post("/{clip_id}/approve-segment")
def approve_segment(clip_id: str, body: SegmentApproval | None = None):
    """User OKs a proposed segment (optionally trimmed). Generating comes next."""
    db = SessionLocal()
    try:
        clip = _get(db, clip_id)
        if clip.status not in ("detected", "approved"):
            raise HTTPException(409, f"Clip is {clip.status}")
        if body and body.start_sec is not None and body.end_sec is not None:
            if not 3 <= body.end_sec - body.start_sec <= 180:
                raise HTTPException(422, "Segment must be 3-180 seconds")
            clip.start_sec, clip.end_sec = body.start_sec, body.end_sec
        clip.status = "approved"
        db.commit()
        return clip.to_dict()
    finally:
        db.close()


class MusicChoice(BaseModel):
    video_id: str
    title: str
    channel: str
    license: str = "youtube"
    start: float = Field(0, ge=0)
    end: float | None = None
    orig_volume: float = Field(1.0, ge=0, le=2)
    music_volume: float = Field(0.25, ge=0, le=2)
    duck: bool = True


@router.put("/{clip_id}/music")
def set_music(clip_id: str, m: MusicChoice):
    if m.end is not None and m.end <= m.start:
        raise HTTPException(422, "Music end must be after start")
    db = SessionLocal()
    try:
        clip = _get(db, clip_id)
        clip.music_video_id, clip.music_title, clip.music_channel = m.video_id, m.title, m.channel
        clip.music_license, clip.music_start, clip.music_end = m.license, m.start, m.end
        clip.orig_volume, clip.music_volume, clip.duck = m.orig_volume, m.music_volume, m.duck
        db.commit()
        return clip.to_dict()
    finally:
        db.close()


@router.delete("/{clip_id}/music")
def clear_music(clip_id: str):
    db = SessionLocal()
    try:
        clip = _get(db, clip_id)
        clip.music_video_id = clip.music_title = clip.music_channel = clip.music_license = None
        clip.music_end, clip.music_start = None, 0.0
        db.commit()
        return clip.to_dict()
    finally:
        db.close()


def _shift(transcript: dict, offset: float) -> dict:
    """Re-time word timestamps so they match a video section that starts `offset` seconds in."""
    return {**transcript, "words": [{**w, "start": w["start"] - offset, "end": w["end"] - offset}
                                    for w in transcript.get("words", [])]}


def run_generate(db, clip_id: str, account_id: str) -> dict:
    """Render the Short (blocking). Used directly when self-hosting and by the queue when hosted."""
    clip = _get(db, clip_id)
    if clip.status not in ("approved", "generated"):
        raise HTTPException(409, "Approve the segment first")
    ok, info = plans.can_generate(db, clip_id, account_id)
    if not ok:
        raise HTTPException(402, {"code": "quota", "message":
            f"{info['label']} plan limit reached ({info['limit']} per {info['per']}).",
            "resets": info["resets"]})

    src = clip.source
    yid = src.youtube_id
    media_dir = os.path.join(settings.media_root, yid)
    transcript = src.transcript
    if not transcript:
        try:
            with open(os.path.join(media_dir, "transcript.json"), encoding="utf-8") as f:
                transcript = json.load(f)
        except FileNotFoundError:
            raise HTTPException(409, "Analyze this video first")
    brand = ensure_brand(db, src.channel_id) if src.channel_id else None

    music = None
    if clip.music_video_id:
        try:
            music = dict(music_path=fetch_audio(clip.music_video_id), music_start=clip.music_start or 0.0,
                         music_end=clip.music_end, orig_volume=clip.orig_volume,
                         music_volume=clip.music_volume, duck=bool(clip.duck))
        except Exception as e:
            log.warning("music fetch failed: %s", str(e)[:800])
            raise HTTPException(502, f"Could not fetch the music track. {friendly_error(e)}")

    start, end, section = clip.start_sec, clip.end_sec, None
    if settings.clipd_mode == "hosted":  # fetch just this segment; the disk is temporary
        try:
            section, offset = download_section(yid, media_dir, start, end)
        except Exception as e:
            log.warning("segment download failed: %s", str(e)[:800])
            raise HTTPException(502, f"Could not download the video segment. {friendly_error(e)}")
        transcript, start, end, source_file = _shift(transcript, offset), start - offset, end - offset, section
    else:
        source_file = os.path.join(media_dir, f"{yid}.mp4")

    out = os.path.join(media_dir, f"{clip.id}.mp4")
    try:
        generate_short(source_file, out, start, end, transcript, brand=brand, music=music,
                       credit=f"Source: {src.channel}")
    except RuntimeError as e:
        raise HTTPException(500, str(e))
    finally:
        if section and os.path.exists(section):
            os.remove(section)
    clip.file_path, clip.status = out, "generated"
    db.commit()
    plans.record_usage(db, clip_id, account_id)
    return {"clip_id": clip_id, "file": out, "credits": build_credits(clip)}


@router.post("/{clip_id}/generate")
def generate_clip(clip_id: str, acct: Account = Depends(current_account)):
    db = SessionLocal()
    try:
        if settings.clipd_mode != "hosted":
            return run_generate(db, clip_id, acct.id)
        clip = _get(db, clip_id)
        if clip.status not in ("approved", "generated"):
            raise HTTPException(409, "Approve the segment first")
        ok, info = plans.can_generate(db, clip_id, acct.id)
        if not ok:
            raise HTTPException(402, {"code": "quota", "message":
                f"{info['label']} plan limit reached ({info['limit']} per {info['per']}).",
                "resets": info["resets"]})
        return {"queued": True, "job": queue.enqueue(db, acct, "generate", clip_id)}
    finally:
        db.close()

@router.post("/{clip_id}/reject")
def reject_clip(clip_id: str):
    db = SessionLocal()
    try:
        clip = _get(db, clip_id)
        clip.status = "rejected"
        db.commit()
        return {"clip_id": clip_id, "status": "rejected"}
    finally:
        db.close()


@router.get("/{clip_id}/video")
def clip_video(clip_id: str):
    db = SessionLocal()
    try:
        clip = db.get(Clip, UUID(clip_id))
        path = clip.file_path if clip else None
    finally:
        db.close()
    if not path or not os.path.exists(path):
        raise HTTPException(404, "Video not generated")
    return FileResponse(path, media_type="video/mp4")


@router.get("/")
def list_clips(status: str | None = None, source_id: str | None = None):
    db = SessionLocal()
    try:
        q = db.query(Clip)
        if status:
            q = q.filter(Clip.status == status)
        if source_id:
            q = q.filter(Clip.source_id == UUID(source_id))
        return [c.to_dict() for c in q.order_by(Clip.score.desc()).all()]
    finally:
        db.close()
