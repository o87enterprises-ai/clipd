import json
import logging
import os

from celery import Celery
from fastapi import HTTPException

from app.config import settings

log = logging.getLogger("clipd.worker")
celery_app = Celery("clipd", broker=settings.redis_url, backend=settings.redis_url)
celery_app.conf.task_serializer = "json"
celery_app.conf.task_always_eager = settings.clipd_eager


def _set_status(db, source, status, error=None):
    source.status, source.error = status, error
    db.commit()


def analyze(db, youtube_id: str, account_id: str) -> str | None:
    """Download, fetch 'most replayed' data, transcribe, then propose clip segments.

    Returns an error message, or None on success. Hosted mode downloads audio only (a few MB
    instead of gigabytes); the video section is fetched later, when a clip is generated.
    """
    from app.models import Clip, SourceVideo
    from app.services import llm
    from app.services.highlight import find_highlights
    from app.services.whisper import transcribe
    from app.services.youtube import download_audio, download_video, replay_heatmap

    source = db.query(SourceVideo).filter_by(youtube_id=youtube_id).first()
    if not source:
        return "Source not found"
    try:
        _set_status(db, source, "analyzing")
        llm.require(db, account_id)
        models, speech = llm.load(db, account_id)
        media_dir = os.path.join(settings.media_root, youtube_id)
        hosted = settings.clipd_mode == "hosted"
        source.local_path = (download_audio if hosted else download_video)(youtube_id, media_dir)
        source.heatmap = replay_heatmap(youtube_id)
        db.commit()

        transcript = transcribe(source.local_path, media_dir, speech)
        source.transcript = transcript
        with open(os.path.join(media_dir, "transcript.json"), "w", encoding="utf-8") as f:
            json.dump(transcript, f)

        db.query(Clip).filter_by(source_id=source.id, status="detected").delete()
        for h in find_highlights(transcript, models, heatmap=source.heatmap):
            db.add(Clip(source_id=source.id, status="detected", **h))
        _set_status(db, source, "analyzed")
        return None
    except Exception as e:  # surface the failure in the UI instead of retrying silently
        from app.services.ytdl import friendly_error

        log.warning("analyze %s failed: %s", youtube_id, str(e)[:800])  # raw text stays in the logs
        db.rollback()
        msg = e.detail["message"] if isinstance(e, HTTPException) else friendly_error(e)
        source = db.query(SourceVideo).filter_by(youtube_id=youtube_id).first()
        if source:
            _set_status(db, source, "error", msg)
        return msg


@celery_app.task
def analyze_source(youtube_id: str, account_id: str):
    from app.db import SessionLocal

    db = SessionLocal()
    try:
        analyze(db, youtube_id, account_id)
    finally:
        db.close()
