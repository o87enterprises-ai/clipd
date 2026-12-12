import json
import os
from uuid import UUID

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from app.config import settings
from app.db import SessionLocal
from app.models import Clip
from app.services.video import generate_short

router = APIRouter(prefix="/clips", tags=["clips"])


@router.post("/{clip_id}/generate")
def generate_clip(clip_id: str):
    db = SessionLocal()
    try:
        clip = db.get(Clip, UUID(clip_id))
        if not clip:
            raise HTTPException(404, "Clip not found")
        yid = clip.source.youtube_id
        media_dir = os.path.join(settings.media_root, yid)
        with open(os.path.join(media_dir, "transcript.json"), encoding="utf-8") as f:
            transcript = json.load(f)
        out = os.path.join(media_dir, f"{clip.id}.mp4")
        try:
            generate_short(os.path.join(media_dir, f"{yid}.mp4"), out,
                           clip.start_sec, clip.end_sec, transcript)
        except RuntimeError as e:
            raise HTTPException(500, str(e))
        clip.file_path, clip.status = out, "generated"
        db.commit()
        return {"clip_id": clip_id, "file": out}
    finally:
        db.close()


@router.post("/{clip_id}/reject")
def reject_clip(clip_id: str):
    db = SessionLocal()
    try:
        clip = db.get(Clip, UUID(clip_id))
        if not clip:
            raise HTTPException(404, "Clip not found")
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
def list_clips(status: str | None = None):
    db = SessionLocal()
    try:
        q = db.query(Clip)
        if status:
            q = q.filter(Clip.status == status)
        return [c.to_dict() for c in q.order_by(Clip.score.desc()).all()]
    finally:
        db.close()
