"""Run: python -m pytest tests -q   (needs ffmpeg on PATH)."""
import os
import subprocess
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.config import settings
from app.models import Base, UsageEvent
from app.services import plans
from app.services.brand import extract_palette
from app.services.captions import _ass_color
from app.services.credits import build_credits, needs_copyright_ack
from app.services.highlight import heat_between, heat_peaks
from app.services.video import build_command, generate_short


@pytest.fixture
def db():
    e = create_engine("sqlite://")
    Base.metadata.create_all(e)
    s = sessionmaker(bind=e)()
    yield s
    s.close()


def ff(tmp, *args):
    subprocess.run(["ffmpeg", "-y", *args], check=True, capture_output=True, cwd=tmp)


def test_ass_color_is_bgr():
    assert _ass_color("#FF3B7A") == "&H007A3BFF"


@pytest.mark.parametrize("plan,limit", [("free", 1), ("pro", 1), ("premium", 7), ("platinum", 1)])
def test_plan_limits(db, monkeypatch, plan, limit):
    monkeypatch.setattr(settings, "clipd_mode", "hosted")
    plans.get_account(db).plan = plan
    db.commit()
    for i in range(limit):
        assert plans.can_generate(db, f"c{i}")[0]
        plans.record_usage(db, f"c{i}")
    assert not plans.can_generate(db, "next")[0]
    assert plans.can_generate(db, "c0")[0]  # regenerating a counted clip is free


def test_plan_window_expires(db, monkeypatch):
    monkeypatch.setattr(settings, "clipd_mode", "hosted")
    plans.get_account(db).plan = "platinum"
    db.add(UsageEvent(account_id="default", clip_id="old", ts=datetime.utcnow() - timedelta(days=1, minutes=1)))
    db.commit()
    assert plans.can_generate(db, "new")[0]


def test_selfhost_unlimited(db, monkeypatch):
    monkeypatch.setattr(settings, "clipd_mode", "selfhost")
    assert plans.can_generate(db, "x")[0]


def test_heatmap_helpers():
    hm = [{"start_time": i * 5, "end_time": i * 5 + 5, "value": v} for i, v in enumerate([.1, .2, 1.0, .9, .1, .1])]
    assert heat_between(hm, 10, 20) > heat_between(hm, 0, 10)
    peaks = heat_peaks(hm, n=2, window=10)
    assert peaks[0][2] == 1.0 and len(peaks) == 2
    (s1, e1, _), (s2, e2, _) = peaks
    assert e1 <= s2 or e2 <= s1  # windows don't overlap


def test_credits_and_copyright():
    src = SimpleNamespace(title="Ep 1", channel="Chan", url="https://youtu.be/x")
    cc = SimpleNamespace(source=src, music_video_id="m1", music_title="Song", music_channel="Artist", music_license="creativeCommon")
    std = SimpleNamespace(source=src, music_video_id="m1", music_title="Song", music_channel="Artist", music_license="youtube")
    none = SimpleNamespace(source=src, music_video_id=None, music_title=None, music_channel=None, music_license=None)
    assert not needs_copyright_ack(cc) and needs_copyright_ack(std) and not needs_copyright_ack(none)
    assert "Music: \"Song\" by Artist" in build_credits(cc) and "Music" not in build_credits(none)


def test_palette_ignores_greys(tmp_path):
    from PIL import Image
    img = Image.new("RGB", (100, 100), (255, 255, 255))
    for x in range(60):
        for y in range(100):
            img.putpixel((x, y), (220, 30, 60))
    p = tmp_path / "a.png"
    img.save(p)
    pal = extract_palette(str(p))
    assert pal, "red region should be picked"
    r, g, b = (int(pal[0][i:i + 2], 16) for i in (1, 3, 5))
    assert r > 180 and g < 80 and b < 100


@pytest.mark.parametrize("duck", [True, False])
def test_generate_with_brand_logo_and_music(tmp_path, duck):
    tmp = str(tmp_path)
    ff(tmp, "-f", "lavfi", "-i", "testsrc2=size=1280x720:rate=25:duration=8", "-f", "lavfi",
       "-i", "sine=frequency=300:duration=8", "-shortest", "-pix_fmt", "yuv420p", "src.mp4")
    ff(tmp, "-f", "lavfi", "-i", "sine=frequency=500:duration=30", "music.wav")
    ff(tmp, "-f", "lavfi", "-i", "color=c=red:s=64x64:d=1", "-frames:v", "1", "logo.png")
    brand = SimpleNamespace(primary="#FF3B7A", secondary="#FFFFFF", accent="#101010", font="Arial",
                            logo_path=os.path.join(tmp, "logo.png"), avatar_path=None, use_avatar_logo=False)
    words = [{"word": " hello", "start": 1 + i * .4, "end": 1.35 + i * .4} for i in range(10)]
    out = os.path.join(tmp, "out.mp4")
    generate_short(os.path.join(tmp, "src.mp4"), out, 1, 7, {"words": words}, brand=brand,
                   music=dict(music_path=os.path.join(tmp, "music.wav"), music_start=5, music_end=20,
                              orig_volume=1.0, music_volume=0.3, duck=duck),
                   credit="Source: Test")
    info = subprocess.run(["ffmpeg", "-i", out], capture_output=True, text=True).stderr
    assert "1080x1920" in info and "Audio:" in info and "Duration: 00:00:06" in info


def test_command_without_music_keeps_original_audio():
    cmd = build_command("in.mp4", "out.mp4", 0, 10, "c.ass")
    assert "0:a?" in cmd and "[aout]" not in " ".join(cmd)
