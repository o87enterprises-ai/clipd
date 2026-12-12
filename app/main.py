from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.db import engine
from app.models import Base
from app.routers import account, brand, clips, discover, music, publish


@asynccontextmanager
async def lifespan(_):
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(title="Clip'd", version="0.2.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_origin_regex=r"https://([a-z0-9-]+\.)?clipd(-[a-z0-9]+)?\.pages\.dev",
    allow_methods=["*"],
    allow_headers=["*"],
)
for r in (account, discover, clips, brand, music, publish):
    app.include_router(r.router)


@app.get("/health")
def health():
    return {"status": "ok", "service": "clipd", "mode": settings.clipd_mode}
