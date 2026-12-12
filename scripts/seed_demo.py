"""Seed a demo source video + clips for UI testing. Run: python -m scripts.seed_demo
Needs ffmpeg on PATH. Creates a synthetic 40s landscape video and fake transcript."""
import json
import os
import subprocess

from app.config import settings
from app.db import SessionLocal, engine
from app.models import Base, Clip, SourceVideo

YID = "demo000test1"
SENTENCE = "this is a demo transcript so you can preview animated captions on the generated short".split()

Base.metadata.create_all(bind=engine)
media = os.path.join(settings.media_root, YID)
os.makedirs(media, exist_ok=True)
mp4 = os.path.join(media, f"{YID}.mp4")
if not os.path.exists(mp4):
    subprocess.run(
        ["ffmpeg", "-y", "-f", "lavfi", "-i", "testsrc2=size=1920x1080:rate=30:duration=40",
         "-f", "lavfi", "-i", "sine=frequency=330:duration=40", "-c:v", "libx264",
         "-pix_fmt", "yuv420p", "-c:a", "aac", mp4],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

words = [{"word": " " + SENTENCE[i % len(SENTENCE)], "start": i * 0.5, "end": i * 0.5 + 0.45} for i in range(80)]
with open(os.path.join(media, "transcript.json"), "w", encoding="utf-8") as f:
    json.dump({"words": words}, f)

db = SessionLocal()
try:
    src = db.query(SourceVideo).filter_by(youtube_id=YID).first()
    if not src:
        src = SourceVideo(youtube_id=YID, title="Demo podcast episode (synthetic)", channel="Demo Channel",
                          duration_sec=40, url=f"https://www.youtube.com/watch?v={YID}", local_path=mp4)
        db.add(src)
        db.flush()
    if db.query(Clip).filter_by(source_id=src.id).count() == 0:
        for s, e, score, why in [(2, 22, 9, "Strong hook and a self-contained insight."),
                                 (12, 34, 7, "Emotional beat with a clear payoff."),
                                 (25, 38, 5, "Decent but needs context.")]:
            db.add(Clip(source_id=src.id, start_sec=s, end_sec=e, score=score, reason=why, status="detected"))
    db.commit()
    print("seeded", db.query(Clip).count(), "clips")
finally:
    db.close()
