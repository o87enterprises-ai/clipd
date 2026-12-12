"""Seed demo data for UI testing (no YouTube/OpenAI needed). Run: python -m scripts.seed_demo
Needs ffmpeg on PATH. Creates a synthetic 40s landscape video, fake transcript, a demo brand kit
and a synthetic 'music track' (video id demomusic01) so the music flow works offline."""
import json
import os
import subprocess

from app.config import settings
from app.db import SessionLocal, engine
from app.models import Base, BrandKit, Clip, SourceVideo

YID, CHAN, MUSIC = "demo000test1", "UCdemo000000000000000000", "demomusic01"
SENTENCE = "this is a demo transcript so you can preview animated captions on the generated short".split()


def ff(*args):
    subprocess.run(["ffmpeg", "-y", *args], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


Base.metadata.create_all(bind=engine)
media = os.path.join(settings.media_root, YID)
os.makedirs(media, exist_ok=True)
mp4 = os.path.join(media, f"{YID}.mp4")
if not os.path.exists(mp4):
    ff("-f", "lavfi", "-i", "testsrc2=size=1920x1080:rate=30:duration=40",
       "-f", "lavfi", "-i", "sine=frequency=330:duration=40", "-c:v", "libx264",
       "-pix_fmt", "yuv420p", "-c:a", "aac", mp4)
mdir = os.path.join(settings.media_root, "music")
os.makedirs(mdir, exist_ok=True)
if not os.path.exists(os.path.join(mdir, f"{MUSIC}.wav")):
    ff("-f", "lavfi", "-i", "aevalsrc=0.4*sin(2*PI*220*t)+0.3*sin(2*PI*277*t)+0.3*sin(2*PI*330*t):d=90:s=44100",
       os.path.join(mdir, f"{MUSIC}.wav"))

words = [{"word": " " + SENTENCE[i % len(SENTENCE)], "start": i * 0.5, "end": i * 0.5 + 0.45} for i in range(80)]
with open(os.path.join(media, "transcript.json"), "w", encoding="utf-8") as f:
    json.dump({"words": words}, f)

heat = [{"start_time": i * 4.0, "end_time": i * 4.0 + 4.0, "value": round(0.2 + 0.8 * (1 if 2 <= i <= 5 else 0.3), 2)}
        for i in range(10)]
db = SessionLocal()
try:
    src = db.query(SourceVideo).filter_by(youtube_id=YID).first()
    if not src:
        src = SourceVideo(youtube_id=YID, title="Demo podcast episode (synthetic)", channel="Demo Channel",
                          channel_id=CHAN, duration_sec=40, view_count=1_250_000, url=f"https://www.youtube.com/watch?v={YID}",
                          local_path=mp4, status="analyzed", heatmap=heat)
        db.add(src)
        db.flush()
    if not db.get(BrandKit, CHAN):
        db.add(BrandKit(channel_id=CHAN, name="Demo Channel", primary="#FF3B7A", secondary="#FFFFFF",
                        accent="#1B1E25", font="Arial", palette=["#FF3B7A", "#1B1E25"]))
    if db.query(Clip).filter_by(source_id=src.id).count() == 0:
        for s, e, score, why in [(2, 22, 9, "Strong hook and a self-contained insight. (replay intensity 91%)"),
                                 (12, 34, 7, "Emotional beat with a clear payoff."),
                                 (25, 38, 5, "Decent but needs context.")]:
            db.add(Clip(source_id=src.id, start_sec=s, end_sec=e, score=score, reason=why, status="detected"))
    db.commit()
    print("seeded", db.query(Clip).count(), "clips")
finally:
    db.close()
