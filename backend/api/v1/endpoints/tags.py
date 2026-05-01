from fastapi import APIRouter, HTTPException
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.db.session import AsyncSessionLocal
from backend.models.document import DocumentModel
from backend.models.segment import ParentSegmentModel, SegmentModel
from backend.models.tag import ParentSegmentTagModel, SegmentTagModel, TagModel
from backend.schemas.retrieval import SegmentResult
from backend.services.tags.taxonomy import TAXONOMY, flatten_taxonomy, taxonomy_to_tree


router = APIRouter()


@router.get("/dimensions")
async def dimensions():
    tree = await counted_tree()
    return {
        "items": [
            {
                "code": dimension["code"],
                "name": dimension["name"],
                "description": dimension["description"],
                "count": dimension.get("tag_count", dimension["count"]),
                "match_count": dimension.get("match_count", 0),
            }
            for dimension in tree["dimensions"]
        ]
    }


@router.get("/tree")
async def tree():
    return await counted_tree()


async def counted_tree() -> dict:
    async with AsyncSessionLocal() as session:
        db_tree = await load_tree_from_database(session)
        if db_tree["dimensions"]:
            return await attach_counts(session, db_tree)
        return await attach_counts(session, taxonomy_to_tree())


@router.post("/extract")
async def extract():
    return {"status": "completed", "mode": "static_customs_policy_taxonomy", "tags": len(flatten_taxonomy())}


@router.post("/seed-database")
async def seed_database():
    async with AsyncSessionLocal() as session:
        return await seed_taxonomy(session)


@router.get("/extract/status")
async def extract_status():
    return {"status": "idle"}


@router.get("/{tag_id}/segments")
async def tag_segments(tag_id: str):
    async with AsyncSessionLocal() as session:
        tag_tree = await load_tree_from_database(session)
        if not tag_tree["dimensions"]:
            tag_tree = taxonomy_to_tree()
        tag_tree = await attach_counts(session, tag_tree)
        match = find_tag(tag_tree.get("dimensions", []), tag_id)
        if not match:
            raise HTTPException(status_code=404, detail="Tag not found")

        tag_ids = collect_tag_ids(match)
        if not tag_ids:
            return {"tag": match, "segments": []}

        segment_ids_result = await session.execute(
            select(SegmentTagModel.segment_id).where(SegmentTagModel.tag_id.in_(tag_ids))
        )
        segment_ids = set(segment_ids_result.scalars().all())

        parent_ids_result = await session.execute(
            select(ParentSegmentTagModel.parent_id).where(ParentSegmentTagModel.tag_id.in_(tag_ids))
        )
        parent_ids = set(parent_ids_result.scalars().all())

        conditions = []
        if segment_ids:
            conditions.append(SegmentModel.id.in_(segment_ids))
        if parent_ids:
            conditions.append(SegmentModel.parent_id.in_(parent_ids))
        if not conditions:
            return {"tag": match, "segments": []}

        segment_result = await session.execute(
            select(SegmentModel)
            .where(or_(*conditions))
            .order_by(SegmentModel.document_id, SegmentModel.segment_index, SegmentModel.id)
            .limit(20)
        )
        segment_rows = segment_result.scalars().all()
        return {"tag": match, "segments": await segment_rows_to_results(session, segment_rows, tag_ids)}


async def attach_counts(session: AsyncSession, tree_data: dict) -> dict:
    return attach_relation_counts(tree_data, await load_tag_segment_ids(session))


async def load_tag_segment_ids(session: AsyncSession) -> dict[int, set[int]]:
    tag_segment_ids: dict[int, set[int]] = {}

    segment_result = await session.execute(select(SegmentTagModel.tag_id, SegmentTagModel.segment_id))
    for tag_id, segment_id in segment_result.all():
        tag_segment_ids.setdefault(tag_id, set()).add(segment_id)

    parent_result = await session.execute(
        select(ParentSegmentTagModel.tag_id, SegmentModel.id).join(
            SegmentModel,
            SegmentModel.parent_id == ParentSegmentTagModel.parent_id,
        )
    )
    for tag_id, segment_id in parent_result.all():
        tag_segment_ids.setdefault(tag_id, set()).add(segment_id)

    return tag_segment_ids


def attach_relation_counts(tree_data: dict, tag_segment_ids: dict[int, set[int]]) -> dict:
    def count_node(node: dict) -> set[int]:
        tag_id = numeric_tag_id(node.get("id"))
        segment_ids = set(tag_segment_ids.get(tag_id, set())) if tag_id is not None else set()
        direct_count = len(segment_ids)
        for child in node.get("children", []):
            segment_ids.update(count_node(child))
        node["direct_count"] = direct_count
        node["count"] = len(segment_ids)
        return segment_ids

    for dimension in tree_data.get("dimensions", []):
        dimension["tag_count"] = dimension.get("count", 0)
        dimension_segment_ids: set[int] = set()
        for child in dimension.get("children", []):
            dimension_segment_ids.update(count_node(child))
        dimension["match_count"] = len(dimension_segment_ids)
    return tree_data


def collect_tag_ids(node: dict) -> list[int]:
    ids: list[int] = []
    tag_id = numeric_tag_id(node.get("id"))
    if tag_id is not None:
        ids.append(tag_id)
    for child in node.get("children", []):
        ids.extend(collect_tag_ids(child))
    return ids


def numeric_tag_id(value) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


async def segment_rows_to_results(session: AsyncSession, segment_rows: list[SegmentModel], tag_ids: list[int]) -> list[SegmentResult]:
    if not segment_rows:
        return []

    doc_ids = {row.document_id for row in segment_rows}
    parent_ids = {row.parent_id for row in segment_rows if row.parent_id}
    docs_result = await session.execute(select(DocumentModel).where(DocumentModel.id.in_(doc_ids)))
    parents_result = await session.execute(select(ParentSegmentModel).where(ParentSegmentModel.id.in_(parent_ids)))
    docs = {row.id: row for row in docs_result.scalars().all()}
    parents = {row.id: row for row in parents_result.scalars().all()}

    results: list[SegmentResult] = []
    for rank, segment in enumerate(segment_rows, start=1):
        doc = docs.get(segment.document_id)
        parent = parents.get(segment.parent_id)
        results.append(
            SegmentResult(
                segment_id=segment.id,
                document_id=segment.document_id,
                parent_id=segment.parent_id,
                parent_title=parent.title if parent else None,
                parent_summary=parent.summary if parent else None,
                filename=doc.filename if doc else "",
                title=doc.title if doc else None,
                original_text=segment.original_text,
                summary=segment.summary or "",
                keywords=segment.keywords or [],
                score=1.0,
                source_paths=["tag_db_relation"],
                rank_in_path={"tag_db_relation": rank},
                raw_scores={"tag_db_relation": 1.0},
                matched_tag_ids=tag_ids,
                section_path=segment.section_path,
                article_no=segment.article_no,
                validity_status=doc.validity_status if doc else "未知",
            )
        )
    return results


def find_tag(dimensions_data: list[dict], tag_id: str) -> dict | None:
    def walk(nodes: list[dict]) -> dict | None:
        for node in nodes:
            if str(node.get("id")) == str(tag_id) or node.get("code") == tag_id:
                return node
            found = walk(node.get("children", []))
            if found:
                return found
        return None

    for dimension in dimensions_data:
        found = walk(dimension.get("children", []))
        if found:
            return found
    return None


async def seed_taxonomy(session: AsyncSession) -> dict:
    dimension_codes = [dimension.code for dimension in TAXONOMY]
    existing = await session.execute(
        select(TagModel).where(TagModel.dimension.in_(dimension_codes)).order_by(TagModel.level.desc())
    )
    for tag in existing.scalars().all():
        await session.delete(tag)
    await session.flush()

    created: dict[tuple[str, str], TagModel] = {}

    def add_nodes(nodes, dimension_code: str, parent: TagModel | None, level: int) -> None:
        for node in nodes:
            model = TagModel(
                name=node.name,
                parent=parent,
                level=level,
                dimension=dimension_code,
                description=format_description(node.description, node.keywords, node.code),
            )
            session.add(model)
            created[(dimension_code, node.code)] = model
            add_nodes(node.children, dimension_code, model, level + 1)

    for dimension in TAXONOMY:
        add_nodes(dimension.nodes, dimension.code, None, 1)

    await session.commit()
    return {"status": "seeded", "dimensions": len(TAXONOMY), "tags": len(created)}


def format_description(description: str, keywords: tuple[str, ...], code: str) -> str:
    keyword_text = "、".join(keywords)
    return f"{description}\ncode: {code}\nkeywords: {keyword_text}".strip()


async def load_tree_from_database(session: AsyncSession) -> dict:
    result = await session.execute(select(TagModel).order_by(TagModel.dimension, TagModel.level, TagModel.id))
    rows = result.scalars().all()
    if not rows:
        return {"id": "customs-policy-taxonomy", "name": "海关政策多维标签体系", "dimensions": []}

    dimension_meta = {dimension.code: dimension for dimension in TAXONOMY}
    by_parent: dict[int | None, list[TagModel]] = {}
    for row in rows:
        by_parent.setdefault(row.parent_id, []).append(row)

    def parse_description(value: str | None) -> tuple[str, list[str], str | None]:
        if not value:
            return "", [], None
        lines = value.splitlines()
        description = lines[0] if lines else ""
        code = None
        keywords: list[str] = []
        for line in lines[1:]:
            if line.startswith("code:"):
                code = line.replace("code:", "", 1).strip()
            if line.startswith("keywords:"):
                keywords = [item.strip() for item in line.replace("keywords:", "", 1).split("、") if item.strip()]
        return description, keywords, code

    def row_to_node(row: TagModel) -> dict:
        description, keywords, code = parse_description(row.description)
        return {
            "id": row.id,
            "code": code or str(row.id),
            "name": row.name,
            "dimension": row.dimension,
            "dimension_name": dimension_meta[row.dimension].name if row.dimension in dimension_meta else row.dimension,
            "parent_code": str(row.parent_id) if row.parent_id else None,
            "level": row.level,
            "description": description,
            "keywords": keywords,
            "children": [row_to_node(child) for child in by_parent.get(row.id, [])],
        }

    dimensions_data = []
    for dimension_code in sorted({row.dimension for row in rows if row.dimension}):
        meta = dimension_meta.get(dimension_code)
        roots = [row for row in by_parent.get(None, []) if row.dimension == dimension_code]
        dimensions_data.append(
            {
                "code": dimension_code,
                "name": meta.name if meta else dimension_code,
                "description": meta.description if meta else "",
                "count": len([row for row in rows if row.dimension == dimension_code]),
                "children": [row_to_node(row) for row in roots],
            }
        )
    return {"id": "customs-policy-taxonomy", "name": "海关政策多维标签体系", "dimensions": dimensions_data}
