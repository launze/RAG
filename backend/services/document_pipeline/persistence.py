from datetime import date

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from backend.models.document import DocumentModel
from backend.models.segment import ParentSegmentModel, SegmentModel
from backend.services.document_pipeline.ingestion import Document
from backend.services.document_pipeline.pipeline import DocumentStore
from backend.services.document_pipeline.segmentation import ParentSegment, Segment


def parse_date(value: str | None) -> date | None:
    if not value:
        return None
    normalized = value.strip().replace("年", "-").replace("月", "-").replace("日", "")
    for part in ("发布", "施行", "实施", "生效"):
        normalized = normalized.replace(part, "")
    normalized = normalized.strip()
    try:
        pieces = [int(piece) for piece in normalized.split("-")[:3]]
        if len(pieces) == 3:
            return date(pieces[0], pieces[1], pieces[2])
    except ValueError:
        return None
    return None


async def sync_store_to_database(session: AsyncSession, store: DocumentStore) -> dict:
    doc_id_map: dict[int, int] = {}
    parent_id_map: dict[int, int] = {}
    document_count = 0
    parent_count = 0
    segment_count = 0

    for doc in store.documents.values():
        stmt = (
            insert(DocumentModel)
            .values(
                filename=doc.filename,
                file_path=doc.file_path,
                relative_path=doc.relative_path,
                source_batch=doc.source_batch,
                file_hash=doc.file_hash,
                title=doc.title,
                issuing_authority=doc.issuing_authority,
                regulation_number=doc.regulation_number,
                publish_date=parse_date(doc.publish_date),
                effective_date=parse_date(doc.effective_date),
                validity_status=doc.validity_status,
                effect_level=doc.effect_level,
                regulation_category=doc.regulation_category,
                source_url=doc.source_url,
                total_segments=doc.total_segments,
                status=doc.status,
                metadata_json=doc.metadata,
            )
            .on_conflict_do_update(
                index_elements=[DocumentModel.file_hash],
                set_={
                    "filename": doc.filename,
                    "file_path": doc.file_path,
                    "relative_path": doc.relative_path,
                    "source_batch": doc.source_batch,
                    "title": doc.title,
                    "issuing_authority": doc.issuing_authority,
                    "regulation_number": doc.regulation_number,
                    "publish_date": parse_date(doc.publish_date),
                    "effective_date": parse_date(doc.effective_date),
                    "validity_status": doc.validity_status,
                    "effect_level": doc.effect_level,
                    "regulation_category": doc.regulation_category,
                    "source_url": doc.source_url,
                    "total_segments": doc.total_segments,
                    "status": doc.status,
                    "metadata": doc.metadata,
                },
            )
            .returning(DocumentModel.id)
        )
        db_doc_id = (await session.execute(stmt)).scalar_one()
        doc_id_map[doc.id] = db_doc_id
        document_count += 1

    for doc in store.documents.values():
        db_doc_id = doc_id_map[doc.id]
        await session.execute(delete(ParentSegmentModel).where(ParentSegmentModel.document_id == db_doc_id))
        await session.flush()
        for parent in store.get_parent_segments_for_document(doc.id):
            model = parent_segment_to_model(parent, db_doc_id)
            session.add(model)
            await session.flush()
            parent_id_map[parent.id] = model.id
            parent_count += 1

        await session.execute(delete(SegmentModel).where(SegmentModel.document_id == db_doc_id))
        for segment in store.get_segments_for_document(doc.id):
            session.add(segment_to_model(segment, db_doc_id, parent_id_map.get(segment.parent_id)))
            segment_count += 1

    await session.commit()
    return {"documents": document_count, "parent_segments": parent_count, "segments": segment_count}


async def load_store_from_database(session: AsyncSession, store: DocumentStore) -> dict:
    result = await session.execute(select(DocumentModel).order_by(DocumentModel.id))
    docs = result.scalars().all()
    if not docs:
        store.reset()
        store._loaded = True
        store.pipeline_status.update(
            {
                "status": "loaded_from_database",
                "stage": "empty_database",
                "documents": 0,
                "parent_segments": 0,
                "segments": 0,
                "total_files": 0,
                "processed_files": 0,
            }
        )
        return {"documents": 0, "segments": 0}

    store.reset()
    for db_doc in docs:
        doc = Document(
            id=db_doc.id,
            filename=db_doc.filename,
            file_path=db_doc.file_path or "",
            relative_path=db_doc.relative_path or db_doc.filename,
            source_batch=db_doc.source_batch,
            file_hash=db_doc.file_hash,
            text="",
            title=db_doc.title,
            issuing_authority=db_doc.issuing_authority,
            regulation_number=db_doc.regulation_number,
            publish_date=db_doc.publish_date.isoformat() if db_doc.publish_date else None,
            effective_date=db_doc.effective_date.isoformat() if db_doc.effective_date else None,
            validity_status=db_doc.validity_status or "未知",
            effect_level=db_doc.effect_level,
            regulation_category=db_doc.regulation_category,
            source_url=db_doc.source_url,
            total_segments=db_doc.total_segments,
            status=db_doc.status,
            metadata=db_doc.metadata_json or {},
        )
        store.documents[doc.id] = doc
        store._hash_to_doc[doc.file_hash] = doc.id

    parent_result = await session.execute(select(ParentSegmentModel).order_by(ParentSegmentModel.document_id, ParentSegmentModel.parent_index))
    parents = parent_result.scalars().all()
    for db_parent in parents:
        if db_parent.document_id not in store.documents:
            continue
        parent = ParentSegment(
            id=db_parent.id,
            stable_id=db_parent.stable_id,
            document_id=db_parent.document_id,
            parent_index=db_parent.parent_index,
            title=db_parent.title,
            summary=db_parent.summary or "",
            keywords=db_parent.keywords or [],
            original_text=db_parent.original_text,
            section_path=db_parent.section_path,
            article_no=db_parent.article_no,
            char_count=db_parent.char_count or len(db_parent.original_text),
            content_hash=db_parent.content_hash or "",
            sentence_start=db_parent.sentence_start,
            sentence_end=db_parent.sentence_end,
            metadata=db_parent.metadata_json or {},
        )
        store.parent_segments[parent.id] = parent

    segment_result = await session.execute(select(SegmentModel).order_by(SegmentModel.document_id, SegmentModel.segment_index))
    segments = segment_result.scalars().all()
    for db_segment in segments:
        if db_segment.document_id not in store.documents:
            continue
        segment = Segment(
            id=db_segment.id,
            stable_id=db_segment.stable_id,
            document_id=db_segment.document_id,
            parent_id=db_segment.parent_id,
            segment_index=db_segment.segment_index,
            original_text=db_segment.original_text,
            summary=db_segment.summary or "",
            keywords=db_segment.keywords or [],
            section_path=db_segment.section_path,
            article_no=db_segment.article_no,
            char_count=db_segment.char_count or len(db_segment.original_text),
            content_hash=db_segment.content_hash or "",
            metadata=db_segment.metadata_json or {},
        )
        store.segments[segment.id] = segment
        store.documents[db_segment.document_id].text += "\n" + segment.original_text

    store._next_document_id = max(store.documents.keys(), default=0) + 1
    store._next_parent_segment_id = max(store.parent_segments.keys(), default=0) + 1
    store._next_segment_id = max(store.segments.keys(), default=0) + 1

    store._loaded = True
    store.pipeline_status.update(
        {
            "status": "loaded_from_database",
            "stage": "completed",
            "documents": len(store.documents),
            "parent_segments": len(store.parent_segments),
            "segments": len(store.segments),
            "total_files": len(store.documents),
            "processed_files": len(store.documents),
        }
    )
    return {"documents": len(store.documents), "parent_segments": len(store.parent_segments), "segments": len(store.segments)}


def parent_segment_to_model(parent: ParentSegment, db_doc_id: int) -> ParentSegmentModel:
    return ParentSegmentModel(
        stable_id=parent.stable_id,
        document_id=db_doc_id,
        parent_index=parent.parent_index,
        title=parent.title,
        summary=parent.summary,
        keywords=parent.keywords,
        keywords_text=" ".join(parent.keywords),
        section_path=parent.section_path,
        article_no=parent.article_no,
        original_text=parent.original_text,
        char_count=parent.char_count,
        content_hash=parent.content_hash,
        sentence_start=parent.sentence_start,
        sentence_end=parent.sentence_end,
        metadata_json=parent.metadata,
    )


def segment_to_model(segment: Segment, db_doc_id: int, db_parent_id: int | None = None) -> SegmentModel:
    return SegmentModel(
        stable_id=segment.stable_id,
        document_id=db_doc_id,
        parent_id=db_parent_id,
        segment_index=segment.segment_index,
        section_path=segment.section_path,
        article_no=segment.article_no,
        original_text=segment.original_text,
        summary=segment.summary,
        keywords=segment.keywords,
        keywords_text=" ".join(segment.keywords),
        char_count=segment.char_count,
        content_hash=segment.content_hash,
        metadata_json=segment.metadata,
    )
