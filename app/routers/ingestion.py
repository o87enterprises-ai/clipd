from fastapi import APIRouter
from pydantic import BaseModel

from app.services.youtube import discover_longform
from app.worker import ingest_pipeline

router = APIRouter(prefix="/ingest", tags=["ingestion"])


class DiscoverRequest(BaseModel):
    query: str
    max_results: int = 5


class IngestRequest(BaseModel):
    youtube_id: str
    url: str
    title: str
    channel: str
    duration_sec: int


@router.post("/discover")
def discover(req: DiscoverRequest):
    return {"videos": discover_longform(req.query, req.max_results)}


@router.post("/start")
def start_ingest(req: IngestRequest):
    ingest_pipeline.delay(req.model_dump())
    return {"status": "queued", "youtube_id": req.youtube_id}
