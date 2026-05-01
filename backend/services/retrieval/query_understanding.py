from __future__ import annotations

from dataclasses import dataclass, field

from sqlalchemy import select

from backend.db.session import AsyncSessionLocal
from backend.models.tag import TagModel
from backend.services.llm_service import chat_json
from backend.services.retrieval.multi_path import score_text, tokenize


@dataclass
class QueryUnderstanding:
    rewritten_query: str
    tag_ids: list[int] = field(default_factory=list)
    must_terms: list[str] = field(default_factory=list)
    optional_terms: list[str] = field(default_factory=list)
    validity_preference: str | None = None
    version_preference: str | None = None
    raw_json: dict = field(default_factory=dict)
    source: str = "fallback"
    error: str | None = None


def query_understanding_from_payload(query: str, payload: dict, source: str = "agent_plan") -> QueryUnderstanding:
    return QueryUnderstanding(
        rewritten_query=str(payload.get("rewritten_query") or payload.get("query") or query),
        tag_ids=normalize_tag_ids(payload.get("tag_ids", [])),
        must_terms=[str(item) for item in payload.get("must_terms", []) if str(item).strip()],
        optional_terms=[str(item) for item in payload.get("optional_terms", []) if str(item).strip()],
        validity_preference=payload.get("validity_preference"),
        version_preference=payload.get("version_preference"),
        raw_json=payload,
        source=source,
    )


async def understand_query(query: str, mode: str = "llm") -> QueryUnderstanding:
    tags = await load_tags()
    if mode == "local":
        return understand_query_locally(query, tags)
    try:
        payload = await understand_query_with_llm(query, tags)
        return QueryUnderstanding(
            rewritten_query=str(payload.get("rewritten_query") or query),
            tag_ids=normalize_tag_ids(payload.get("tag_ids", [])),
            must_terms=[str(item) for item in payload.get("must_terms", []) if str(item).strip()],
            optional_terms=[str(item) for item in payload.get("optional_terms", []) if str(item).strip()],
            validity_preference=payload.get("validity_preference"),
            version_preference=payload.get("version_preference"),
            raw_json=payload,
            source="llm",
        )
    except Exception as exc:
        result = understand_query_locally(query, tags)
        result.source = "local_fallback"
        result.error = str(exc)
        return result


def understand_query_locally(query: str, tags: list[dict]) -> QueryUnderstanding:
    tag_ids = match_tags_locally(query, tags)
    terms = tokenize(query)
    return QueryUnderstanding(
        rewritten_query=query,
        tag_ids=tag_ids,
        optional_terms=terms,
        raw_json={"rewritten_query": query, "tag_ids": tag_ids, "optional_terms": terms},
        source="local",
    )


async def load_tags() -> list[dict]:
    async with AsyncSessionLocal() as session:
        result = await session.execute(select(TagModel).order_by(TagModel.dimension, TagModel.level, TagModel.id))
        rows = result.scalars().all()
    return [
        {
            "id": row.id,
            "name": row.name,
            "dimension": row.dimension or "",
            "description": row.description or "",
        }
        for row in rows
    ]


async def understand_query_with_llm(query: str, tags: list[dict]) -> dict:
    tag_text = "\n".join([f"- id={tag['id']} dimension={tag['dimension']} name={tag['name']}" for tag in tags[:240]])
    system_prompt = "你是海关政策检索查询理解助手。只输出 JSON。"
    user_prompt = f"""
用户问题：{query}

可选标签：
{tag_text}

请输出：
{{
  "rewritten_query": "适合检索法规片段的改写问题",
  "tag_ids": [1, 2],
  "must_terms": ["必须命中的关键词"],
  "optional_terms": ["可扩展关键词"],
  "validity_preference": "现行有效/历史版本/全部/空",
  "version_preference": "最新版本/历史沿革/空"
}}

要求：
1. 标签体系是多维、多级、多选；同一 dimension 下也可以选择多个 tag id。
2. tag_ids 只能使用上方可选标签中的 id，优先选择与问题高度相关的标签，最多 12 个。
3. 不确定时多选相关父级和子级标签，不要为了单选而丢弃相关标签。
"""
    return await chat_json(system_prompt, user_prompt)


def normalize_tag_ids(values: list) -> list[int]:
    normalized: list[int] = []
    for value in values:
        try:
            tag_id = int(value)
        except (TypeError, ValueError):
            continue
        if tag_id not in normalized:
            normalized.append(tag_id)
    return normalized[:12]


def match_tags_locally(query: str, tags: list[dict], limit: int = 12) -> list[int]:
    terms = tokenize(query)
    scored: list[tuple[float, int]] = []
    for tag in tags:
        haystack = f"{tag['name']} {tag['description']}"
        score = score_text(terms, haystack, "", semantic=True)
        if score > 0:
            scored.append((score, tag["id"]))
    scored.sort(reverse=True)
    return [tag_id for _, tag_id in scored[:limit]]
