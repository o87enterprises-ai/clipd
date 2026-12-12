import json
import os

from celery import Celery

from app.config import settings

celery_app = Celery("clipd", broker=settings.redis_url, backend=settings.redis_url)
celery_app.conf.task_serializer = "json"
celery_app.conf.task_always_eager = settings.clipd_eager


def _set_status(db, source, status, error=None):
    source.status, source.error = status, error
    db.commit()


@celery_app.task
def analyze_source(youtube_id: str):
    """Download, fetch 'most replayed' data, transcribe, then propose clip segments."""
    from app.db import SessionLocal
    from app.models import Clip, SourceVideo
    from app.services.highlight import find_highlights
    from app.services.whisper import transcribe
    from app.services.youtube import download_video, replay_heatmap

    db = SessionLocal()
    try:
        source = db.query(SourceVideo).filter_by(youtube_id=youtube_id).first()
        if not source:
            return
        _set_status(db, source, "analyzing")
        media_dir = os.path.join(settings.media_root, youtube_id)
        source.local_path = download_video(youtube_id, media_dir)
        source.heatmap = replay_heatmap(youtube_id)
        db.commit()

        transcript = transcribe(source.local_path, media_dir)
        with open(os.path.join(media_dir, "transcript.json"), "w", encoding="utf-8") as f:
            json.dump(transcript, f)

        db.query(Clip).filter_by(source_id=source.id, status="detected").delete()
        for h in find_highlights(transcript, heatmap=source.heatmap):
            db.add(Clip(source_id=source.id, status="detected", **h))
        _set_status(db, source, "analyzed")
    except Exception as e:  # surface the failure in the UI instead of retrying silently
        db.rollback()
        source = db.query(SourceVideo).filter_by(youtube_id=youtube_id).first()
        if source:
            _set_status(db, source, "error", str(e)[:500])
    finally:
        db.close()
