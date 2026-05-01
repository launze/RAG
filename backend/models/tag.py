from datetime import datetime

from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.db.base import Base
from backend.models.segment import ParentSegmentModel


class TagModel(Base):
    __tablename__ = "gw_tags"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    parent_id: Mapped[int | None] = mapped_column(ForeignKey("gw_tags.id"), index=True)
    level: Mapped[int] = mapped_column(Integer, default=0)
    dimension: Mapped[str | None] = mapped_column(String(100), index=True)
    description: Mapped[str | None] = mapped_column(Text)
    doc_count: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    parent = relationship("TagModel", remote_side=[id])
    segments = relationship("SegmentTagModel", back_populates="tag", cascade="all, delete-orphan")


class SegmentTagModel(Base):
    __tablename__ = "gw_segment_tags"

    segment_id: Mapped[int] = mapped_column(
        ForeignKey("gw_segments.id", ondelete="CASCADE"),
        primary_key=True,
    )
    tag_id: Mapped[int] = mapped_column(ForeignKey("gw_tags.id", ondelete="CASCADE"), primary_key=True)
    confidence: Mapped[float] = mapped_column(Float, default=1.0)

    segment = relationship("SegmentModel", back_populates="tags")
    tag = relationship("TagModel", back_populates="segments")


class ParentSegmentTagModel(Base):
    __tablename__ = "gw_parent_segment_tags"

    parent_id: Mapped[int] = mapped_column(
        ForeignKey("gw_parent_segments.id", ondelete="CASCADE"),
        primary_key=True,
    )
    tag_id: Mapped[int] = mapped_column(ForeignKey("gw_tags.id", ondelete="CASCADE"), primary_key=True)
    confidence: Mapped[float] = mapped_column(Float, default=1.0)

    parent = relationship("ParentSegmentModel", back_populates="tags")
    tag = relationship("TagModel")
