import os

from app.config import settings
from app.services.youtube import search_videos

MUSIC_CATEGORY = "10"


def search_music(query: str, cc_only: bool = True) -> list[dict]:
    """Music search. Creative Commons only by default: those tracks may be reused with
    attribution. Anything else (license 'youtube') is likely to draw a Content ID claim."""
    return search_videos(query, order="relevance", cc_only=cc_only, duration="any",
                         category_id=MUSIC_CATEGORY, max_results=10)


def fetch_audio(video_id: str) -> str:
    import yt_dlp

    out_dir = os.path.join(settings.media_root, "music")
    os.makedirs(out_dir, exist_ok=True)
    for f in os.listdir(out_dir):
        if f.startswith(video_id + "."):
            return os.path.join(out_dir, f)
    opts = {"format": "bestaudio/best", "outtmpl": os.path.join(out_dir, f"{video_id}.%(ext)s"),
            "quiet": True, "no_warnings": True}
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(f"https://www.youtube.com/watch?v={video_id}", download=True)
        return ydl.prepare_filename(info)
