from googleapiclient.http import MediaFileUpload

from app.config import settings
from fastapi import HTTPException
from google.auth.exceptions import RefreshError
from googleapiclient.discovery import build

from app.services import yt_oauth


def upload_for(db, account_id: str, file_path: str, title: str, description: str, tags: list[str],
               privacy: str = "private", publish_at: str | None = None) -> str:
    """Upload to the account's own channel, turning failures into messages the user can act on."""
    creds = None if settings.clipd_dry_run else yt_oauth.credentials_for(db, account_id)
    if not creds and not settings.clipd_dry_run:
        raise HTTPException(409, {"code": "youtube_not_connected",
                                  "message": "Connect your YouTube channel under Settings first."})
    try:
        return upload_short(creds, file_path, title, description, tags, privacy, publish_at)
    except RefreshError:
        raise HTTPException(409, {"code": "youtube_not_connected",
                                  "message": "Your YouTube sign-in expired. Connect again under Settings."})
    except Exception as e:
        raise HTTPException(502, f"Upload failed: {str(e)[:300]}")


def upload_short(creds, file_path: str, title: str, description: str, tags: list[str],
                 privacy: str = "private", publish_at: str | None = None,
                 category_id: str = "24") -> str:
    """Upload a vertical <=3 min video; YouTube auto-classifies it as a Short.
    videos.insert default quota: 100/day (1600 units each)."""
    if settings.clipd_dry_run:
        return "DRYRUN0000"
    yt = build("youtube", "v3", credentials=creds, cache_discovery=False)
    body = {
        "snippet": {"title": title[:100], "description": description[:5000],
                    "tags": tags[:30], "categoryId": category_id},
        "status": {"privacyStatus": privacy, "selfDeclaredMadeForKids": False},
    }
    if publish_at:
        body["status"]["privacyStatus"] = "private"  # required for scheduled publish
        body["status"]["publishAt"] = publish_at
    media = MediaFileUpload(file_path, mimetype="video/mp4", resumable=True)
    request = yt.videos().insert(part="snippet,status", body=body, media_body=media)
    response = None
    while response is None:
        _, response = request.next_chunk()
    return response["id"]
