import os
import re

from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

from app.config import settings


def get_youtube_client():
    creds = Credentials.from_authorized_user_file(settings.youtube_token_file)
    return build("youtube", "v3", credentials=creds)


def _parse_iso8601(d: str) -> int:
    m = re.match(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", d)
    h, mnt, s = (int(x) if x else 0 for x in m.groups())
    return h * 3600 + mnt * 60 + s


def discover_longform(query: str, max_results: int = 5, min_duration_sec: int = 600):
    """search.list costs 100 quota units/call; cache results upstream."""
    yt = get_youtube_client()
    resp = yt.search().list(
        q=query, part="id", type="video", videoDuration="long",
        maxResults=max_results, order="relevance",
    ).execute()
    ids = [i["id"]["videoId"] for i in resp.get("items", [])]
    if not ids:
        return []
    details = yt.videos().list(id=",".join(ids), part="contentDetails,snippet").execute()
    out = []
    for item in details.get("items", []):
        dur = _parse_iso8601(item["contentDetails"]["duration"])
        if dur >= min_duration_sec:
            out.append({
                "youtube_id": item["id"],
                "title": item["snippet"]["title"],
                "channel": item["snippet"]["channelTitle"],
                "duration_sec": dur,
                "url": f"https://www.youtube.com/watch?v={item['id']}",
            })
    return out


def download_video(youtube_id: str, output_dir: str) -> str:
    """Download with yt-dlp; always merges to <id>.mp4."""
    import yt_dlp

    os.makedirs(output_dir, exist_ok=True)
    opts = {
        "format": "bestvideo[height<=1080]+bestaudio/best",
        "outtmpl": os.path.join(output_dir, f"{youtube_id}.%(ext)s"),
        "merge_output_format": "mp4",
        "quiet": True,
        "no_warnings": True,
    }
    with yt_dlp.YoutubeDL(opts) as ydl:
        ydl.download([f"https://www.youtube.com/watch?v={youtube_id}"])
    return os.path.join(output_dir, f"{youtube_id}.mp4")
