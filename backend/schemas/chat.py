from pydantic import BaseModel, Field


class ChatMessage(BaseModel):
    role: str
    content: str


class ChatRequest(BaseModel):
    query: str
    history: list[ChatMessage] = Field(default_factory=list)
    model_id: str | None = None
    intent_model_id: str | None = None
    tool_model_id: str | None = None
    fast_model_id: str | None = None
    answer_model_id: str | None = None


class ChatResponse(BaseModel):
    answer: str
    sources: list[dict]
    injected_segments: list[dict] = Field(default_factory=list)
    documents: list[dict] = Field(default_factory=list)
    frontend_actions: list[dict] = Field(default_factory=list)
    tool_calls: list[dict]
    model: dict | None = None
    followup_questions: list[str] = Field(default_factory=list)


class ChatModelOption(BaseModel):
    id: str
    provider: str
    model: str
    label: str
    recommended_use: str | None = None
    enabled: bool = True
