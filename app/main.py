from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.db import engine
from app.models import Base
from app.routers import account, admin, auth, billing, brand, clips, discover, jobs, music, publish, reels, youtube
from app.services.auth import current_account


@asynccontextmanager
async def lifespan(_):
    if settings.clipd_mode == "hosted" and len(settings.secret_key) < 24:
        raise RuntimeError("Hosted mode needs SECRET_KEY (24+ random characters)")
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(title="Clip'd", version="0.3.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_origin_regex=r"https://([a-z0-9-]+\.)?clipd(-[a-z0-9]+)?\.pages\.dev",
    allow_methods=["*"],
    allow_headers=["*"],
)
# Public: /config, /auth/*, /billing/webhook (signature checked), /health.
# Everything else needs a signed-in account (self-host: the single local account).
for r in (account, auth, billing, admin, youtube):
    app.include_router(r.router)
app.include_router(jobs.router)  # /jobs checks the account itself; /internal/tick checks a secret
for r in (discover, clips, brand, music, publish, reels):
    app.include_router(r.router, dependencies=[Depends(current_account)])


@app.get("/health")
def health():
    return {"status": "ok", "service": "clipd", "mode": settings.clipd_mode}
