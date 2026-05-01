from datetime import date, datetime

from sqlalchemy import Date, DateTime, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.db.base import Base


class DocumentModel(Base):
    __tablename__ = "gw_documents"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    filename: Mapped[str] = mapped_column(String(500), nullable=False)
    file_path: Mapped[str | None] = mapped_column(String(1000))
    relative_path: Mapped[str | None] = mapped_column(String(1000))
    source_batch: Mapped[str | None] = mapped_column(String(100))
    file_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    title: Mapped[str | None] = mapped_column(String(500))
    doc_type: Mapped[str | None] = mapped_column(String(50))
    issuing_authority: Mapped[str | None] = mapped_column(String(200))
    regulation_number: Mapped[str | None] = mapped_column(String(200), index=True)
    publish_date: Mapped[date | None] = mapped_column(Date)
    effective_date: Mapped[date | None] = mapped_column(Date, index=True)
    validity_status: Mapped[str | None] = mapped_column(String(50), index=True)
    effect_level: Mapped[str | None] = mapped_column(String(100))
    regulation_category: Mapped[str | None] = mapped_column(String(200))
    source_url: Mapped[str | None] = mapped_column(String(1000))
    source: Mapped[str | None] = mapped_column(String(200))
    total_segments: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(20), default="pending", index=True)
    error_message: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    metadata_json: Mapped[dict] = mapped_column("metadata", JSONB, default=dict)

    segments = relationship("SegmentModel", back_populates="document", cascade="all, delete-orphan")
    parent_segments = relationship("ParentSegmentModel", back_populates="document", cascade="all, delete-orphan")
