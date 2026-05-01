from pydantic import BaseModel


class DocumentOut(BaseModel):
    id: int
    filename: str
    relative_path: str
    source_batch: str | None = None
    file_hash: str
    title: str | None = None
    issuing_authority: str | None = None
    regulation_number: str | None = None
    publish_date: str | None = None
    effective_date: str | None = None
    validity_status: str = "未知"
    effect_level: str | None = None
    total_segments: int = 0
    status: str = "completed"


class SegmentOut(BaseModel):
    id: int
    stable_id: str
    document_id: int
    parent_id: int | None = None
    segment_index: int
    section_path: str | None = None
    article_no: str | None = None
    original_text: str
    summary: str
    keywords: list[str]
    char_count: int


class DocumentDetail(DocumentOut):
    segments: list[SegmentOut]
