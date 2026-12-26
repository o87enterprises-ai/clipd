import os
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.config import settings
from app.db import SessionLocal
from app.models import Account, Clip, UsageEvent
from app.services.auth import current_account
from app.services.credits import build_credits, needs_copyright_ack
from app.services.upload import upload_for

router = APIRouter(prefix="/publish", tags=["publishing"])


class ApproveRequest(BaseModel):
    clip_id: str
    title: str
    description: str = ""
    tags: list[str] = []
    privacy: str = "private"  # private | unlisted | public
    publish_at: str | None = None
    ack_copyright: bool = False


def _clip(db, clip_id: str) -> Clip:
    clip = db.get(Clip, UUID(clip_id))
    if not clip:
        raise HTTPException(404, "Clip not found")
    return clip


@router.get("/{clip_id}/credits")
def credits(clip_id: str):
    """Attribution block + copyright warning, shown to the user before final approval."""
    db = SessionLocal()
    try:
        clip = _clip(db, clip_id)
        return {"credits": build_credits(clip), "needs_ack": needs_copyright_ack(clip),
                "warning": ("This music is under the standard YouTube license. Attribution does not "
                            "grant reuse rights: Content ID may claim, mute or block the video.")
                if needs_copyright_ack(clip) else None}
    finally:
        db.close()


@router.post("/approve")
def approve_and_upload(req: ApproveRequest, acct: Account = Depends(current_account)):
    if req.privacy not in ("private", "unlisted", "public"):
        raise HTTPException(422, "invalid privacy")
    db = SessionLocal()
    try:
        clip = _clip(db, req.clip_id)
        # hosted: whoever generated a Short owns it (recorded as their usage)
        if settings.clipd_mode == "hosted" and not db.query(UsageEvent).filter_by(
                clip_id=str(clip.id), account_id=acct.id).first():
            raise HTTPException(404, "Clip not found")
        if clip.status != "generated":
            raise HTTPException(400, f"Clip status is {clip.status}; generate it first")
        if not clip.file_path or not os.path.exists(clip.file_path):
            raise HTTPException(400, "Clip file missing; regenerate")
        if needs_copyright_ack(clip) and not req.ack_copyright:
            raise HTTPException(409, {"code": "copyright_ack_required",
                                      "message": "Acknowledge the music copyright risk to continue."})

        description = f"{req.description}\n\n{build_credits(clip)}\n#Shorts".strip()
        short_id = upload_for(db, acct.id, clip.file_path, req.title, description, req.tags,
                              req.privacy, req.publish_at)

        clip.youtube_short_id, clip.status = short_id, "uploaded"
        clip.title, clip.description, clip.tags = req.title, description, req.tags
        db.commit()
        return {"youtube_short_id": short_id, "url": f"https://youtube.com/shorts/{short_id}"}
    finally:
        db.close()
