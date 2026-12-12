from fastapi import APIRouter, HTTPException
from googleapiclient.errors import HttpError
from pydantic import BaseModel

from app.config import settings
from app.services.keys import MissingKeyError, get_api_key
from app.services.music import search_music

router = APIRouter(prefix="/music", tags=["music"])


class MusicSearch(BaseModel):
    query: str
    cc_only: bool = True


@router.post("/search")
def search(req: MusicSearch):
    if settings.clipd_dry_run and not get_api_key():  # offline demo track (dry-run mode only)
        return {"tracks": [{"youtube_id": "demomusic01", "title": "Demo synthetic chord (offline)",
                            "channel": "Demo Artist", "license": "creativeCommon", "duration_sec": 90,
                            "thumbnail": None, "view_count": 0, "embeddable": True}]}
    try:
        return {"tracks": search_music(req.query, req.cc_only)}
    except MissingKeyError as e:
        raise HTTPException(400, {"code": "missing_key", "message": str(e)})
    except HttpError as e:
        raise HTTPException(502, {"code": "youtube_error", "message": f"YouTube API: {e._get_reason()}"})
