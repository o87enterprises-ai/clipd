import glob
import os
import subprocess

from openai import OpenAI

from app.config import settings

SEG_SEC = 1200  # 20-min mp3 segments stay well under the API's 25 MB file limit


def _transcribe_file(client, path: str) -> dict:
    with open(path, "rb") as f:
        return client.audio.transcriptions.create(
            model=settings.whisper_model, file=f, response_format="verbose_json",
            timestamp_granularities=["word"],
        ).model_dump()


def transcribe(video_path: str, work_dir: str) -> dict:
    """Extract mono 16 kHz mp3 in 20-min segments, transcribe each, merge with offsets."""
    client = OpenAI(api_key=settings.openai_api_key, base_url=settings.llm_base_url or None)
    pattern = os.path.join(work_dir, "seg%03d.mp3")
    for old in glob.glob(os.path.join(work_dir, "seg*.mp3")):
        os.remove(old)
    subprocess.run(
        ["ffmpeg", "-y", "-i", video_path, "-vn", "-ac", "1", "-ar", "16000", "-b:a", "48k",
         "-f", "segment", "-segment_time", str(SEG_SEC), pattern],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    words, text = [], []
    for i, seg in enumerate(sorted(glob.glob(os.path.join(work_dir, "seg*.mp3")))):
        part = _transcribe_file(client, seg)
        off = i * SEG_SEC
        for w in part.get("words") or []:
            words.append({"word": w["word"], "start": w["start"] + off, "end": w["end"] + off})
        text.append(part.get("text", ""))
    return {"text": " ".join(text), "words": words}
