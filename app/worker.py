import json
import os
import subprocess

from celery import Celery

from app.config import settings

celery_app = Celery("clipd", broker=settings.redis_url, backend=settings.redis_url)
celery_app.conf.task_serializer = "json"


@celery_app.task(bind=True, autoretry_for=(Exception,), retry_backoff=True, max_retries=3)
def ingest_pipeline(self, video: dict):
    from app.db import SessionLocal
    from app.models import SourceVideo
    from app.services.whisper import transcribe
    from app.services.youtube import download_video

    yid = video["youtube_id"]
    media_dir = os.path.join(settings.media_root, yid)
    mp4_path = download_video(yid, media_dir)

    wav_path = os.path.join(media_dir, "audio.wav")
    subprocess.run(
        ["ffmpeg", "-y", "-i", mp4_path, "-vn", "-acodec", "pcm_s16le", "-ar", "16000", "-ac", "1", wav_path],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    transcript = transcribe(wav_path)
    with open(os.path.join(media_dir, "transcript.json"), "w", encoding="utf-8") as f:
        json.dump(transcript, f)

    db = SessionLocal()
    try:
        if not db.query(SourceVideo).filter_by(youtube_id=yid).first():
            db.add(SourceVideo(
                youtube_id=yid, title=video.get("title"), channel=video.get("channel"),
                duration_sec=video.get("duration_sec"), url=video.get("url"), local_path=mp4_path,
            ))
            db.commit()
    finally:
        db.close()

    detect_highlights.delay(yid, media_dir)


@celery_app.task
def detect_highlights(youtube_id: str, media_dir: str):
    from app.db import SessionLocal
    from app.models import Clip, SourceVideo
    from app.services.highlight import find_highlights

    with open(os.path.join(media_dir, "transcript.json"), encoding="utf-8") as f:
        transcript = json.load(f)
    highlights = find_highlights(transcript)

    db = SessionLocal()
    try:
        source = db.query(SourceVideo).filter_by(youtube_id=youtube_id).first()
        if not source:
            return
        for h in highlights:
            db.add(Clip(source_id=source.id, status="detected", **h))
        db.commit()
    finally:
        db.close()
