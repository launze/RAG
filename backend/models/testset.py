from datetime import datetime

from sqlalchemy import DateTime, Integer, String, Text
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from backend.db.base import Base


class TestsetModel(Base):
    __tablename__ = "gw_testset"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    question: Mapped[str] = mapped_column(Text, nullable=False)
    answer: Mapped[str] = mapped_column(Text, nullable=False)
    key_points: Mapped[list[str]] = mapped_column(ARRAY(Text), default=list)
    source_segment_ids: Mapped[list[int]] = mapped_column(ARRAY(Integer), default=list)
    regulation_refs: Mapped[list[str]] = mapped_column(ARRAY(Text), default=list)
    difficulty: Mapped[str] = mapped_column(String(20), default="medium")
    category: Mapped[str | None] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    metadata_json: Mapped[dict] = mapped_column("metadata", JSONB, default=dict)
