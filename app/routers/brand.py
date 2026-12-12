import os
import re
from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, UploadFile
from pydantic import BaseModel

from app.config import settings
from app.db import SessionLocal
from app.models import BrandKit
from app.services.brand import ensure_brand

router = APIRouter(prefix="/brand", tags=["brand"])
ChannelId = Annotated[str, Path(pattern=r"^[\w-]{1,40}$")]  # also keeps it safe as a directory name
HEX = re.compile(r"^#[0-9A-Fa-f]{6}$")


class BrandUpdate(BaseModel):
    primary: str | None = None
    secondary: str | None = None
    accent: str | None = None
    font: str | None = None
    use_avatar_logo: bool | None = None


@router.get("/{channel_id}")
def get_brand(channel_id: ChannelId, refresh: bool = False):
    db = SessionLocal()
    try:
        return ensure_brand(db, channel_id, refresh).to_dict()
    finally:
        db.close()


@router.put("/{channel_id}")
def update_brand(channel_id: ChannelId, body: BrandUpdate):
    db = SessionLocal()
    try:
        kit = ensure_brand(db, channel_id)
        for k, v in body.model_dump(exclude_none=True).items():
            if k in ("primary", "secondary", "accent") and not HEX.match(v):
                raise HTTPException(422, f"{k} must be #RRGGBB")
            setattr(kit, k, v)
        db.commit()
        return kit.to_dict()
    finally:
        db.close()


@router.post("/{channel_id}/logo")
async def upload_logo(channel_id: ChannelId, file: UploadFile):
    if file.content_type not in ("image/png", "image/jpeg"):
        raise HTTPException(422, "Logo must be PNG or JPEG")
    data = await file.read()
    if len(data) > 2_000_000:
        raise HTTPException(422, "Logo must be under 2 MB")
    d = os.path.join(settings.media_root, "brand", re.sub(r"[^\w-]", "", channel_id))
    os.makedirs(d, exist_ok=True)
    path = os.path.join(d, "logo" + (".png" if file.content_type == "image/png" else ".jpg"))
    with open(path, "wb") as f:
        f.write(data)
    db = SessionLocal()
    try:
        kit = ensure_brand(db, channel_id)
        kit.logo_path = path
        db.commit()
        return kit.to_dict()
    finally:
        db.close()
