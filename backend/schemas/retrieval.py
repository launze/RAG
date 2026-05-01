from pydantic import BaseModel, Field


DEFAULT_PATHS = ["tag_summary_vector", "summary_hybrid", "text_hybrid"]


class RetrievalRequest(BaseModel):
    query: str
    top_k: int = Field(default=10, ge=1, le=50)
    paths_enabled: list[str] = Field(default_factory=lambda: DEFAULT_PATHS.copy())
    rerank: bool = True
    query_understanding_mode: str = "llm"
    candidate_strategy: str = "light_filter"
    max_candidates: int = Field(default=80, ge=1, le=200)
    tag_filter: list[int] | None = None
    validity_filter: str | None = None
    query_understanding: dict | None = None


class SegmentResult(BaseModel):
    segment_id: int
    document_id: int
    parent_id: int | None = None
    parent_title: str | None = None
    parent_summary: str | None = None
    filename: str
    title: str | None = None
    original_text: str
    summary: str
    keywords: list[str]
    score: float
    source_paths: list[str]
    rank_in_path: dict[str, int]
    raw_scores: dict[str, float] = {}
    matched_tag_ids: list[int] = []
    section_path: str | None = None
    article_no: str | None = None
    validity_status: str = "未知"


class PathResult(BaseModel):
    segments: list[SegmentResult]
    count: int
    time_ms: int


class RetrievalDebugResponse(BaseModel):
    query: str
    final_segments: list[SegmentResult]
    path_details: dict[str, PathResult]
    timing: dict[str, int]
    total_candidates: int
    unique_candidates: int
    candidate_strategy: str
    debug_trace: dict = {}
