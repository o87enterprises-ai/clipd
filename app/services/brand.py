import colorsys
import os
import urllib.request

from app.config import settings
from app.models import BrandKit
from app.services.youtube import get_client


def _hex(rgb) -> str:
    return "#%02X%02X%02X" % tuple(rgb)


def extract_palette(image_path: str, n: int = 6) -> list[str]:
    """Dominant colors, most frequent first, ignoring near-white/black/grey."""
    from PIL import Image

    img = Image.open(image_path).convert("RGB").resize((120, 120))
    q = img.quantize(colors=n)
    pal = q.getpalette()[: n * 3]
    out = []
    for count, idx in sorted(q.getcolors(), reverse=True):
        r, g, b = pal[idx * 3: idx * 3 + 3]
        h, s, v = colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)
        if s > 0.35 and 0.25 < v < 0.98:
            out.append(_hex((r, g, b)))
    return out


def ensure_brand(db, channel_id: str, refresh: bool = False) -> BrandKit:
    """Read the channel's public branding (name, avatar, description) and derive a kit.
    Fonts can't be detected from YouTube; they stay user-selectable."""
    kit = db.get(BrandKit, channel_id)
    if kit and not refresh:
        return kit
    kit = kit or BrandKit(channel_id=channel_id)
    try:
        yt = get_client()
        ch = yt.channels().list(part="snippet,brandingSettings", id=channel_id).execute()["items"][0]
        sn = ch["snippet"]
        kit.name = sn["title"]
        kit.description = sn.get("description", "")[:500]
        url = sn["thumbnails"].get("high", sn["thumbnails"]["default"])["url"]
        d = os.path.join(settings.media_root, "brand", channel_id)
        os.makedirs(d, exist_ok=True)
        path = os.path.join(d, "avatar.jpg")
        urllib.request.urlretrieve(url, path)
        kit.avatar_path = path
        pal = extract_palette(path)
        kit.palette = pal
        if pal:
            kit.primary = pal[0]
            if len(pal) > 1:
                kit.accent = pal[1]
    except Exception:
        kit.name = kit.name or channel_id  # keep defaults if branding can't be read
    db.merge(kit)
    db.commit()
    return db.get(BrandKit, channel_id)
