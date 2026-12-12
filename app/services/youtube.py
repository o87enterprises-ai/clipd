import os
import re
import time

from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

from app.config import settings
from app.services.keys import MissingKeyError, get_api_key

_CACHE: dict = {}
CACHE_TTL = 6 * 3600  # search.list costs 100 quota units; reuse results


def get_client(write: bool = False):
    """Read calls use an API key when we have one; uploads always need OAuth."""
    key = get_api_key()
    if key and not write:
        return build("youtube", "v3", developerKey=key, cache_discovery=False)
    if os.path.exists(settings.youtube_token_file):
        creds = Credentials.from_authorized_user_file(settings.youtube_token_file)
        return build("youtube", "v3", credentials=creds, cache_discovery=False)
    raise MissingKeyError("No YouTube API key or OAuth token configured")


get_youtube_client = lambda: get_client(write=True)  # noqa: E731  (used by upload)


def _parse_iso8601(d: str) -> int:
    m = re.match(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", d)
    h, mnt, s = (int(x) if x else 0 for x in m.groups())
    return h * 3600 + mnt * 60 + s


def _cached(key, fn):
    hit = _CACHE.get(key)
    if hit and time.time() - hit[0] < CACHE_TTL:
        return hit[1]
    val = fn()
    _CACHE[key] = (time.time(), val)
    return val


def video_details(yt, ids: list[str]) -> list[dict]:
    if not ids:
        return []
    resp = yt.videos().list(id=",".join(ids), part="snippet,contentDetails,statistics,status").execute()
    out = []
    for it in resp.get("items", []):
        sn, st = it["snippet"], it.get("statistics", {})
        thumbs = sn.get("thumbnails", {})
        out.append({
            "youtube_id": it["id"], "title": sn["title"], "channel": sn["channelTitle"],
            "channel_id": sn["channelId"], "duration_sec": _parse_iso8601(it["contentDetails"]["duration"]),
            "view_count": int(st.get("viewCount", 0)), "like_count": int(st.get("likeCount", 0)),
            "published": sn.get("publishedAt"),
            "thumbnail": (thumbs.get("medium") or thumbs.get("default") or {}).get("url"),
            "license": it.get("status", {}).get("license", "youtube"),
            "embeddable": it.get("status", {}).get("embeddable", True),
            "url": f"https://www.youtube.com/watch?v={it['id']}",
        })
    return out


def search_videos(query: str, order: str = "viewCount", cc_only: bool = False,
                  duration: str = "long", channel_id: str | None = None,
                  category_id: str | None = None, max_results: int = 12) -> list[dict]:
    def run():
        yt = get_client()
        params = dict(q=query, part="id", type="video", order=order, maxResults=max_results,
                      videoDuration=duration, videoEmbeddable="true")
        if cc_only:
            params["videoLicense"] = "creativeCommon"
        if channel_id:
            params["channelId"] = channel_id
        if category_id:
            params["videoCategoryId"] = category_id
        ids = [i["id"]["videoId"] for i in yt.search().list(**params).execute().get("items", [])]
        return video_details(yt, ids)

    return _cached(("v", query, order, cc_only, duration, channel_id, category_id, max_results), run)


def search_channels(query: str, max_results: int = 6) -> list[dict]:
    def run():
        yt = get_client()
        resp = yt.search().list(q=query, part="id", type="channel", maxResults=max_results).execute()
        ids = [i["id"]["channelId"] for i in resp.get("items", [])]
        if not ids:
            return []
        det = yt.channels().list(id=",".join(ids), part="snippet,statistics").execute()
        return [{
            "channel_id": c["id"], "title": c["snippet"]["title"],
            "description": c["snippet"].get("description", "")[:200],
            "subscribers": int(c["statistics"].get("subscriberCount", 0)),
            "video_count": int(c["statistics"].get("videoCount", 0)),
            "thumbnail": c["snippet"]["thumbnails"].get("default", {}).get("url"),
        } for c in det.get("items", [])]

    return _cached(("c", query, max_results), run)


def download_video(youtube_id: str, output_dir: str) -> str:
    """Download with yt-dlp; always merges to <id>.mp4."""
    import yt_dlp

    os.makedirs(output_dir, exist_ok=True)
    opts = {
        "format": "bestvideo[height<=1080]+bestaudio/best",
        "outtmpl": os.path.join(output_dir, f"{youtube_id}.%(ext)s"),
        "merge_output_format": "mp4", "quiet": True, "no_warnings": True,
    }
    with yt_dlp.YoutubeDL(opts) as ydl:
        ydl.download([f"https://www.youtube.com/watch?v={youtube_id}"])
    return os.path.join(output_dir, f"{youtube_id}.mp4")


def replay_heatmap(youtube_id: str) -> list[dict]:
    """'Most replayed' curve via yt-dlp (not part of the official API; may be empty)."""
    import yt_dlp

    try:
        with yt_dlp.YoutubeDL({"quiet": True, "skip_download": True, "no_warnings": True}) as ydl:
            info = ydl.extract_info(f"https://www.youtube.com/watch?v={youtube_id}", download=False)
        return info.get("heatmap") or []
    except Exception:
        return []
