from openai import OpenAI

from app.config import settings


def transcribe(audio_path: str) -> dict:
    """Whisper verbose_json with word timestamps. Note: API file limit is 25 MB;
    a 16 kHz mono WAV is ~1.9 MB/min, so long videos must be chunked or use mp3/flac."""
    client = OpenAI(api_key=settings.openai_api_key)
    with open(audio_path, "rb") as f:
        resp = client.audio.transcriptions.create(
            model="whisper-1",
            file=f,
            response_format="verbose_json",
            timestamp_granularities=["word"],
        )
    return resp.model_dump()
