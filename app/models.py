import uuid
from datetime import datetime

from sqlalchemy import JSON, Column, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import declarative_base, relationship

Base = declarative_base()


class SourceVideo(Base):
    __tablename__ = "source_videos"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    youtube_id = Column(String(20), unique=True, nullable=False)
    title = Column(Text)
    channel = Column(String(255))
    duration_sec = Column(Integer)
    url = Column(Text)
    discovered_at = Column(DateTime, default=datetime.utcnow)
    local_path = Column(Text, nullable=True)
    clips = relationship("Clip", back_populates="source")


class Clip(Base):
    __tablename__ = "clips"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    source_id = Column(UUID(as_uuid=True), ForeignKey("source_videos.id"))
    start_sec = Column(Float)
    end_sec = Column(Float)
    score = Column(Float)
    reason = Column(Text)
    file_path = Column(Text, nullable=True)
    # detected -> generated -> uploaded (or rejected)
    status = Column(String(32), default="detected")
    title = Column(Text)
    description = Column(Text)
    tags = Column(JSON)
    youtube_short_id = Column(String(20), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    source = relationship("SourceVideo", back_populates="clips")

    def to_dict(self):
        return {
            "id": str(self.id),
            "source_id": str(self.source_id),
            "youtube_id": self.source.youtube_id if self.source else None,
            "start_sec": self.start_sec,
            "end_sec": self.end_sec,
            "score": self.score,
            "reason": self.reason,
            "file_path": self.file_path,
            "status": self.status,
            "title": self.title,
            "source_title": self.source.title if self.source else None,
            "source_url": self.source.url if self.source else None,
            "channel": self.source.channel if self.source else None,
            "youtube_short_id": self.youtube_short_id,
        }
