from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.db import engine
from app.models import Base
from app.routers import clips, ingestion, publish


@asynccontextmanager
async def lifespan(_):
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(title="Clip'd", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(ingestion.router)
app.include_router(clips.router)
app.include_router(publish.router)


@app.get("/health")
def health():
    return {"status": "ok", "service": "clipd"}
