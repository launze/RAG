from datetime import datetime

from sqlalchemy import DateTime, Integer, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from backend.db.base import Base


class RetrievalLogModel(Base):
    __tablename__ = "gw_retrieval_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    query: Mapped[str] = mapped_column(Text, nullable=False)
    es_summary_results: Mapped[dict | None] = mapped_column(JSONB)
    vec_summary_results: Mapped[dict | None] = mapped_column(JSONB)
    es_text_results: Mapped[dict | None] = mapped_column(JSONB)
    vec_text_results: Mapped[dict | None] = mapped_column(JSONB)
    merged_results: Mapped[dict | None] = mapped_column(JSONB)
    final_results: Mapped[dict | None] = mapped_column(JSONB)
    total_time_ms: Mapped[int | None] = mapped_column(Integer)
    es_summary_time_ms: Mapped[int | None] = mapped_column(Integer)
    vec_summary_time_ms: Mapped[int | None] = mapped_column(Integer)
    es_text_time_ms: Mapped[int | None] = mapped_column(Integer)
    vec_text_time_ms: Mapped[int | None] = mapped_column(Integer)
    merge_time_ms: Mapped[int | None] = mapped_column(Integer)
    rerank_time_ms: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
