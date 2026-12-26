import uuid
from datetime import datetime

from sqlalchemy import (JSON, BigInteger, Boolean, Column, DateTime, Float, ForeignKey,
                        Integer, String, Text)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import declarative_base, relationship

Base = declarative_base()


class SourceVideo(Base):
    __tablename__ = "source_videos"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    youtube_id = Column(String(20), unique=True, nullable=False)
    title = Column(Text)
    channel = Column(String(255))
    channel_id = Column(String(40))
    duration_sec = Column(Integer)
    view_count = Column(BigInteger)
    thumbnail = Column(Text)
    url = Column(Text)
    discovered_at = Column(DateTime, default=datetime.utcnow)
    local_path = Column(Text, nullable=True)
    # selected -> analyzing -> analyzed | error
    status = Column(String(16), default="selected")
    error = Column(Text, nullable=True)
    heatmap = Column(JSON, nullable=True)  # "most replayed" data when available
    transcript = Column(JSON, nullable=True)  # kept in the DB: hosted disks are wiped between runs
    clips = relationship("Clip", back_populates="source")

    def to_dict(self):
        return {
            "id": str(self.id), "youtube_id": self.youtube_id, "title": self.title,
            "channel": self.channel, "channel_id": self.channel_id,
            "duration_sec": self.duration_sec, "view_count": self.view_count,
            "thumbnail": self.thumbnail, "url": self.url, "status": self.status,
            "error": self.error, "has_heatmap": bool(self.heatmap),
            "clip_count": len(self.clips),
        }


class Clip(Base):
    __tablename__ = "clips"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    source_id = Column(UUID(as_uuid=True), ForeignKey("source_videos.id"))
    start_sec = Column(Float)
    end_sec = Column(Float)
    score = Column(Float)
    reason = Column(Text)
    file_path = Column(Text, nullable=True)
    # detected -> approved (segment) -> generated -> uploaded | rejected
    status = Column(String(32), default="detected")
    title = Column(Text)
    description = Column(Text)
    tags = Column(JSON)
    youtube_short_id = Column(String(20), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    # background music
    music_video_id = Column(String(20), nullable=True)
    music_title = Column(Text, nullable=True)
    music_channel = Column(String(255), nullable=True)
    music_license = Column(String(32), nullable=True)  # youtube | creativeCommon
    music_start = Column(Float, default=0.0)
    music_end = Column(Float, nullable=True)
    orig_volume = Column(Float, default=1.0)
    music_volume = Column(Float, default=0.25)
    duck = Column(Boolean, default=True)
    source = relationship("SourceVideo", back_populates="clips")

    def to_dict(self):
        s = self.source
        return {
            "id": str(self.id), "source_id": str(self.source_id),
            "youtube_id": s.youtube_id if s else None,
            "start_sec": self.start_sec, "end_sec": self.end_sec,
            "score": self.score, "reason": self.reason, "file_path": self.file_path,
            "status": self.status, "title": self.title,
            "source_title": s.title if s else None, "source_url": s.url if s else None,
            "channel": s.channel if s else None, "channel_id": s.channel_id if s else None,
            "youtube_short_id": self.youtube_short_id,
            "music": None if not self.music_video_id else {
                "video_id": self.music_video_id, "title": self.music_title,
                "channel": self.music_channel, "license": self.music_license,
                "start": self.music_start, "end": self.music_end,
                "orig_volume": self.orig_volume, "music_volume": self.music_volume,
                "duck": self.duck,
            },
        }


class BrandKit(Base):
    __tablename__ = "brand_kits"
    channel_id = Column(String(40), primary_key=True)
    name = Column(String(255))
    primary = Column(String(9), default="#FFD400")    # caption highlight / accents
    secondary = Column(String(9), default="#FFFFFF")  # caption base text
    accent = Column(String(9), default="#000000")     # outline / lower-third bg
    font = Column(String(64), default="Arial")
    avatar_path = Column(Text, nullable=True)
    logo_path = Column(Text, nullable=True)           # user-provided logo
    use_avatar_logo = Column(Boolean, default=False)
    palette = Column(JSON, nullable=True)
    description = Column(Text, nullable=True)

    def to_dict(self):
        return {c.name: getattr(self, c.name) for c in self.__table__.columns}


class Account(Base):
    __tablename__ = "accounts"
    id = Column(String(64), primary_key=True)
    plan = Column(String(16), default="free")
    created_at = Column(DateTime, default=datetime.utcnow)
    email = Column(String(255), unique=True, nullable=True)
    password_hash = Column(Text, nullable=True)
    is_admin = Column(Boolean, default=False)
    comped = Column(Boolean, default=False)  # free plan set by an admin; billing never changes it
    stripe_customer_id = Column(String(64), nullable=True, index=True)
    stripe_subscription_id = Column(String(64), nullable=True)
    plan_status = Column(String(24), nullable=True)  # trialing | active | past_due | canceled
    trial_end = Column(DateTime, nullable=True)


class Reel(Base):
    """A reel made from the user's own uploads."""
    __tablename__ = "reels"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    account_id = Column(String(64), index=True)
    title = Column(Text)
    status = Column(String(10), default="queued")  # queued | rendering | done | error
    error = Column(Text, nullable=True)
    file_path = Column(Text, nullable=True)
    options = Column(JSON)                         # uploaded file names, script, title, direction
    note = Column(Text, nullable=True)             # the style followed, and anything left out
    created_at = Column(DateTime, default=datetime.utcnow)

    def to_dict(self):
        return {"id": str(self.id), "title": self.title, "status": self.status, "error": self.error,
                "note": self.note, "youtube_id": (self.options or {}).get("youtube_id")}


class AIKey(Base):
    """An account's own inference key (encrypted). "llm" rows are tried in id order; one "speech" row."""
    __tablename__ = "ai_keys"
    id = Column(Integer, primary_key=True, autoincrement=True)
    account_id = Column(String(64), index=True)
    purpose = Column(String(8))  # llm | speech
    provider = Column(String(16))
    model = Column(String(120))
    base_url = Column(Text, default="")
    key_enc = Column(Text, default="")


class YouTubeLink(Base):
    """The channel an account connected for posting (refresh token encrypted)."""
    __tablename__ = "youtube_links"
    account_id = Column(String(64), primary_key=True)
    channel_id = Column(String(40))
    channel_title = Column(String(255))
    token_enc = Column(Text)


class Job(Base):
    """Hosted work queue: analyze a video or generate a Short. Higher plans are served first."""
    __tablename__ = "jobs"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    account_id = Column(String(64), index=True)
    kind = Column(String(12))                      # analyze | generate | reel
    ref = Column(String(40))                       # youtube_id or clip_id
    payload = Column(JSON, nullable=True)
    priority = Column(Integer, default=0)          # plan tier at enqueue time
    status = Column(String(10), default="queued", index=True)  # queued | running | done | error
    error = Column(Text, nullable=True)
    est_seconds = Column(Integer, default=60)
    seconds = Column(Float, default=0.0)           # wall time actually used (the metered cost)
    created_at = Column(DateTime, default=datetime.utcnow, index=True)
    started_at = Column(DateTime, nullable=True)
    finished_at = Column(DateTime, nullable=True)


class SearchCache(Base):
    """Previous YouTube search results, stored as plain JSON text to save API quota."""
    __tablename__ = "search_cache"
    key = Column(String(64), primary_key=True)  # sha256 of the request
    kind = Column(String(8))                    # videos | channels
    query = Column(Text)
    payload = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow)


class SearchLog(Base):
    """One row per discover request; units > 0 only when YouTube was actually called."""
    __tablename__ = "search_log"
    id = Column(Integer, primary_key=True, autoincrement=True)
    account_id = Column(String(64), index=True)
    ts = Column(DateTime, default=datetime.utcnow, index=True)
    units = Column(Integer, default=0)


class UsageEvent(Base):
    """One row per clip generated; regenerating the same clip is free."""
    __tablename__ = "usage_events"
    id = Column(Integer, primary_key=True, autoincrement=True)
    account_id = Column(String(64), index=True)
    clip_id = Column(String(36), unique=True)
    ts = Column(DateTime, default=datetime.utcnow)


class PromoCode(Base):
    __tablename__ = "promo_codes"
    id = Column(Integer, primary_key=True, autoincrement=True)
    code_hash = Column(String(64), unique=True, nullable=False)  # sha256 of the lowercased code
    plan = Column(String(16), default="platinum")
    max_uses = Column(Integer, default=1)
    uses = Column(Integer, default=0)
    expires_at = Column(DateTime, nullable=True)
    note = Column(String(120), default="")
    created_at = Column(DateTime, default=datetime.utcnow)
