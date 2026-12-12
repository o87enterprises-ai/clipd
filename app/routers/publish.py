import os
from uuid import UUID

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.db import SessionLocal
from app.models import Clip
from app.services.upload import upload_short

router = APIRouter(prefix="/publish", tags=["publishing"])


class ApproveRequest(BaseModel):
    clip_id: str
    title: str
    description: str = ""
    tags: list[str] = []
    privacy: str = "private"  # private | unlisted | public
    publish_at: str | None = None


@router.post("/approve")
def approve_and_upload(req: ApproveRequest):
    if req.privacy not in ("private", "unlisted", "public"):
        raise HTTPException(422, "invalid privacy")
    db = SessionLocal()
    try:
        clip = db.get(Clip, UUID(req.clip_id))
        if not clip:
            raise HTTPException(404, "Clip not found")
        if clip.status != "generated":
            raise HTTPException(400, f"Clip status is {clip.status}; generate it first")
        if not clip.file_path or not os.path.exists(clip.file_path):
            raise HTTPException(400, "Clip file missing; regenerate")

        src = clip.source
        description = (f"{req.description}\n\nOriginal: {src.url}\nChannel: {src.channel}\n#Shorts").strip()
        try:
            short_id = upload_short(clip.file_path, req.title, description, req.tags,
                                    req.privacy, req.publish_at)
        except Exception as e:
            raise HTTPException(500, f"Upload failed: {e}")

        clip.youtube_short_id, clip.status = short_id, "uploaded"
        clip.title, clip.description, clip.tags = req.title, description, req.tags
        db.commit()
        return {"youtube_short_id": short_id, "url": f"https://youtube.com/shorts/{short_id}"}
    finally:
        db.close()
