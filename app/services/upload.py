from googleapiclient.http import MediaFileUpload

from app.config import settings
from app.services.youtube import get_youtube_client


def upload_short(file_path: str, title: str, description: str, tags: list[str],
                 privacy: str = "private", publish_at: str | None = None,
                 category_id: str = "24") -> str:
    """Upload a vertical <=3 min video; YouTube auto-classifies it as a Short.
    videos.insert default quota: 100/day (1600 units each)."""
    if settings.clipd_dry_run:
        return "DRYRUN0000"
    yt = get_youtube_client()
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
