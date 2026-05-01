from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.db.base import Base


class SegmentModel(Base):
    __tablename__ = "gw_segments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    stable_id: Mapped[str] = mapped_column(String(128), nullable=False, unique=True, index=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("gw_documents.id", ondelete="CASCADE"), index=True)
    parent_id: Mapped[int | None] = mapped_column(ForeignKey("gw_parent_segments.id", ondelete="SET NULL"), index=True)
    segment_index: Mapped[int] = mapped_column(Integer, nullable=False)
    section_path: Mapped[str | None] = mapped_column(String(500))
    article_no: Mapped[str | None] = mapped_column(String(50))
    original_text: Mapped[str] = mapped_column(Text, nullable=False)
    summary: Mapped[str | None] = mapped_column(Text)
    keywords: Mapped[list[str]] = mapped_column(ARRAY(Text), default=list)
    keywords_text: Mapped[str | None] = mapped_column(Text)
    es_doc_id: Mapped[str | None] = mapped_column(String(128))
    weaviate_summary_uuid: Mapped[str | None] = mapped_column(String(64))
    weaviate_text_uuid: Mapped[str | None] = mapped_column(String(64))
    char_count: Mapped[int | None] = mapped_column(Integer)
    content_hash: Mapped[str | None] = mapped_column(String(64))
    start_offset: Mapped[int | None] = mapped_column(Integer)
    end_offset: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    metadata_json: Mapped[dict] = mapped_column("metadata", JSONB, default=dict)

    document = relationship("DocumentModel", back_populates="segments")
    parent = relationship("ParentSegmentModel", back_populates="children")
    tags = relationship("SegmentTagModel", back_populates="segment", cascade="all, delete-orphan")


class ParentSegmentModel(Base):
    __tablename__ = "gw_parent_segments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    stable_id: Mapped[str] = mapped_column(String(128), nullable=False, unique=True, index=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("gw_documents.id", ondelete="CASCADE"), index=True)
    parent_index: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str | None] = mapped_column(String(500))
    summary: Mapped[str | None] = mapped_column(Text)
    keywords: Mapped[list[str]] = mapped_column(ARRAY(Text), default=list)
    keywords_text: Mapped[str | None] = mapped_column(Text)
    section_path: Mapped[str | None] = mapped_column(String(500))
    article_no: Mapped[str | None] = mapped_column(String(50))
    original_text: Mapped[str] = mapped_column(Text, nullable=False)
    char_count: Mapped[int | None] = mapped_column(Integer)
    content_hash: Mapped[str | None] = mapped_column(String(64))
    sentence_start: Mapped[int | None] = mapped_column(Integer)
    sentence_end: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    metadata_json: Mapped[dict] = mapped_column("metadata", JSONB, default=dict)

    document = relationship("DocumentModel", back_populates="parent_segments")
    children = relationship("SegmentModel", back_populates="parent")
    tags = relationship("ParentSegmentTagModel", back_populates="parent", cascade="all, delete-orphan")
