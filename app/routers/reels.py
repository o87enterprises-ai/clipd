import logging
import os
import shutil
from typing import Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from app.config import settings
from app.db import SessionLocal
from app.models import Account, Reel
from app.services import llm, plans, queue
from app.services.auth import current_account
from app.services.reels import probe, render
from app.services.upload import upload_for

log = logging.getLogger("clipd.reels")
router = APIRouter(prefix="/reels", tags=["reels"])
MB = 1024 * 1024
MAX_CLIPS = 10


def upload_limit() -> int:
    # Cloud Run rejects request bodies over 32 MB, and its disk is RAM.
    return (30 if settings.clipd_mode == "hosted" else 500) * MB


def _dir(reel_id) -> str:
    return os.path.join(settings.media_root, "reels", str(reel_id))


def _check_quota(db, reel_id: str, account_id: str):
    ok, info = plans.can_generate(db, reel_id, account_id)
    if not ok:
        raise HTTPException(402, {"code": "quota", "message":
            f"{info['label']} plan limit reached ({info['limit']} per {info['per']}).", "resets": info["resets"]})


def run_reel(db, reel_id: str, account_id: str):
    """Render the reel (blocking). Used directly when self-hosting and by the queue when hosted."""
    reel = db.get(Reel, UUID(reel_id))
    _check_quota(db, reel_id, account_id)
    d, o = _dir(reel.id), reel.options
    path = lambda name: os.path.join(d, name) if name else None
    if not all(os.path.exists(path(n)) for n in [*o["clips"], o["voice"], o["reference"]] if n):
        raise HTTPException(409, "Your upload expired before it was processed. Please upload it again.")
    models, speech = llm.load(db, account_id)
    notes: list[str] = []
    reel.status = "rendering"
    db.commit()
    reel.file_path = render(d, [path(n) for n in o["clips"]], voice=path(o["voice"]), script=o["script"],
                            reference=path(o["reference"]), title=o["title"], models=models, speech=speech,
                            direction=o.get("direction", ""), notes=notes)
    reel.status, reel.error, reel.note = "done", None, " ".join(notes) or None
    db.commit()
    plans.record_usage(db, reel_id, account_id)
    for n in [*o["clips"], o["voice"], o["reference"]]:  # keep only the result
        if n and os.path.exists(path(n)):
            os.remove(path(n))


@router.post("")
def create_reel(clips: list[UploadFile] = File(default=[]), voice: UploadFile | None = File(default=None),
                reference: UploadFile | None = File(default=None), script: str = Form("", max_length=1200),
                title: str = Form("", max_length=80), direction: str = Form("", max_length=600),
                acct: Account = Depends(current_account)):
    script = script.strip()
    if not (clips or voice or script):
        raise HTTPException(422, "Add at least one clip, a voice recording or a script.")
    if len(clips) > MAX_CLIPS:
        raise HTTPException(422, f"Use at most {MAX_CLIPS} clips.")
    db = SessionLocal()
    reel_id = uuid4()
    d = _dir(reel_id)
    queued = False
    try:
        _check_quota(db, str(reel_id), acct.id)
        os.makedirs(d, exist_ok=True)
        left = upload_limit()

        def save(up: UploadFile | None, stem: str) -> str | None:
            nonlocal left
            if up is None:
                return None
            name = stem + os.path.splitext(up.filename or "")[1].lower()[:6]
            if not name.replace(".", "").replace("_", "").isalnum():
                name = stem
            with open(os.path.join(d, name), "wb") as f:
                while chunk := up.file.read(MB):
                    left -= len(chunk)
                    if left < 0:
                        raise HTTPException(413, f"Uploads are limited to {upload_limit() // MB} MB in total.")
                    f.write(chunk)
            try:
                probe(os.path.join(d, name))
            except ValueError as e:
                raise HTTPException(422, f"{up.filename}: {e}")
            return name

        options = {"clips": [save(c, f"clip{i}") for i, c in enumerate(clips)], "voice": save(voice, "voice"),
                   "reference": save(reference, "reference"), "script": script, "title": title.strip(),
                   "direction": direction.strip()}
        reel = Reel(id=reel_id, account_id=acct.id, title=title.strip() or "Untitled reel",
                    status="queued", options=options)
        db.add(reel)
        db.commit()
        if settings.clipd_mode == "hosted":
            try:
                queue.enqueue(db, acct, "reel", str(reel_id))
            except HTTPException:
                db.delete(reel)
                db.commit()
                raise
            queued = True
        else:
            try:
                run_reel(db, str(reel_id), acct.id)
                queued = True
            except Exception as e:
                db.rollback()
                log.warning("reel failed: %s", str(e)[:800])
                msg = str(e.detail if isinstance(e, HTTPException) else e)[:500]
                reel.status, reel.error = "error", msg
                db.commit()
        return reel.to_dict()
    finally:
        if not queued:
            shutil.rmtree(d, ignore_errors=True)
        db.close()


@router.get("")
def list_reels(acct: Account = Depends(current_account)):
    db = SessionLocal()
    try:
        q = db.query(Reel).filter_by(account_id=acct.id).order_by(Reel.created_at.desc()).limit(50)
        return [r.to_dict() for r in q]
    finally:
        db.close()


@router.get("/{reel_id}/video")
def reel_video(reel_id: UUID, acct: Account = Depends(current_account)):
    db = SessionLocal()
    try:
        reel = db.get(Reel, reel_id)
        path = reel.file_path if reel and reel.account_id == acct.id else None
    finally:
        db.close()
    if not path or not os.path.exists(path):
        raise HTTPException(404, "This reel is no longer on the server. Make it again.")
    return FileResponse(path, media_type="video/mp4")


class PublishBody(BaseModel):
    privacy: Literal["private", "unlisted", "public"] = "private"
    description: str = Field("", max_length=4000)


@router.post("/{reel_id}/publish")
def publish_reel(reel_id: UUID, body: PublishBody, acct: Account = Depends(current_account)):
    db = SessionLocal()
    try:
        reel = db.get(Reel, reel_id)
        if not reel or reel.account_id != acct.id:
            raise HTTPException(404, "Reel not found")
        if reel.options.get("youtube_id"):
            raise HTTPException(409, "This reel is already on YouTube.")
        if not reel.file_path or not os.path.exists(reel.file_path):
            raise HTTPException(404, "This reel is no longer on the server. Make it again.")
        video_id = upload_for(db, acct.id, reel.file_path, reel.title, f"{body.description}\n\n#Shorts".strip(),
                              [], body.privacy)
        reel.options = {**reel.options, "youtube_id": video_id}
        db.commit()
        return reel.to_dict()
    finally:
        db.close()
