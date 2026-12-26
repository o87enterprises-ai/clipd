from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.db import SessionLocal
from app.models import Account, YouTubeLink
from app.services import yt_oauth
from app.services.auth import current_account

router = APIRouter(prefix="/youtube", tags=["youtube"])


def _status(db, account_id: str) -> dict:
    link = db.get(YouTubeLink, account_id)
    return {"available": yt_oauth.configured(), "channel": link.channel_title if link else None}


@router.get("")
def status(acct: Account = Depends(current_account)):
    db = SessionLocal()
    try:
        return _status(db, acct.id)
    finally:
        db.close()


@router.get("/connect")
def connect(acct: Account = Depends(current_account)):
    if not yt_oauth.configured():
        raise HTTPException(503, "YouTube sign-in isn't set up on this server yet.")
    return {"url": yt_oauth.consent_url(acct.id)}


class FinishBody(BaseModel):
    code: str = Field(max_length=1000)
    state: str = Field(max_length=1000)


@router.post("/finish")
def finish(body: FinishBody, acct: Account = Depends(current_account)):
    db = SessionLocal()
    try:
        yt_oauth.finish(db, acct.id, body.code, body.state)
        return _status(db, acct.id)
    except ValueError as e:
        raise HTTPException(422, str(e))
    finally:
        db.close()


@router.delete("")
def disconnect(acct: Account = Depends(current_account)):
    db = SessionLocal()
    try:
        yt_oauth.disconnect(db, acct.id)
        return _status(db, acct.id)
    finally:
        db.close()
