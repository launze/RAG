from functools import lru_cache
from pathlib import Path
import time

from backend.config import get_settings
from backend.services.document_pipeline.ingestion import (
    Document,
    parse_metadata,
    read_text_file,
    sha256_text,
    source_batch_for,
)
from backend.services.document_pipeline.segmentation import ParentSegment, Segment, split_document


class DocumentStore:
    def __init__(self) -> None:
        self.documents: dict[int, Document] = {}
        self.parent_segments: dict[int, ParentSegment] = {}
        self.segments: dict[int, Segment] = {}
        self._hash_to_doc: dict[str, int] = {}
        self._next_document_id = 1
        self._next_segment_id = 1
        self._next_parent_segment_id = 1
        self._loaded = False
        self.pipeline_status: dict = {
            "status": "idle",
            "stage": "not_started",
            "total_files": 0,
            "processed_files": 0,
            "documents": 0,
            "segments": 0,
            "errors": [],
            "started_at": None,
            "finished_at": None,
        }

    def reset(self) -> None:
        self.documents.clear()
        self.parent_segments.clear()
        self.segments.clear()
        self._hash_to_doc.clear()
        self._next_document_id = 1
        self._next_segment_id = 1
        self._next_parent_segment_id = 1
        self._loaded = False

    def load_from_directory(self, root: Path, max_files: int | None = None, force: bool = False) -> None:
        if self._loaded and not force:
            return
        if force:
            self.reset()
        started = time.time()
        self.pipeline_status = {
            "status": "running",
            "stage": "ingestion",
            "total_files": 0,
            "processed_files": 0,
            "documents": 0,
            "segments": 0,
            "errors": [],
            "started_at": started,
            "finished_at": None,
        }
        if not root.exists():
            self.pipeline_status.update({"status": "completed", "stage": "source_missing", "finished_at": time.time()})
            self._loaded = True
            return

        files = sorted([p for p in root.rglob("*") if p.suffix.lower() in {".md", ".txt"}])
        if max_files:
            files = files[:max_files]
        self.pipeline_status["total_files"] = len(files)
        settings = get_settings()
        for path in files:
            try:
                self.add_file(path, root, settings.segment_target_chars)
            except Exception as exc:  # pragma: no cover - defensive status reporting
                self.pipeline_status["errors"].append({"path": str(path), "error": str(exc)})
            finally:
                self.pipeline_status["processed_files"] += 1
        self._loaded = True
        self.pipeline_status.update(
            {
                "status": "completed",
                "stage": "completed",
                "documents": len(self.documents),
                "segments": len(self.segments),
                "finished_at": time.time(),
            }
        )

    def add_file(self, path: Path, root: Path, target_chars: int) -> Document | None:
        text = read_text_file(path)
        if not text:
            return None
        file_hash = sha256_text(text)
        if file_hash in self._hash_to_doc:
            return self.documents[self._hash_to_doc[file_hash]]

        doc_id = self._next_document_id
        self._next_document_id += 1
        relative_path = str(path.relative_to(root))
        metadata = parse_metadata(text, path.name)
        doc = Document(
            id=doc_id,
            filename=path.name,
            file_path=str(path),
            relative_path=relative_path,
            source_batch=source_batch_for(path, root),
            file_hash=file_hash,
            text=text,
            **metadata,
        )
        self.documents[doc_id] = doc
        self._hash_to_doc[file_hash] = doc_id

        segments = split_document(doc_id, file_hash, text, target_chars)
        for segment in segments:
            parent = ParentSegment(
                id=self._next_parent_segment_id,
                stable_id=f"{file_hash[:16]}:parent:{segment.segment_index:04d}:{segment.content_hash[:12]}",
                document_id=doc_id,
                parent_index=segment.segment_index,
                title=segment.section_path or segment.article_no or f"片段 {segment.segment_index}",
                summary=segment.summary,
                keywords=segment.keywords,
                original_text=segment.original_text,
                section_path=segment.section_path,
                article_no=segment.article_no,
                char_count=segment.char_count,
                content_hash=segment.content_hash,
                metadata={"source": "local_split_single_child_parent"},
            )
            self.parent_segments[parent.id] = parent
            self._next_parent_segment_id += 1
            segment.id = self._next_segment_id
            segment.parent_id = parent.id
            self._next_segment_id += 1
            self.segments[segment.id] = segment
        doc.total_segments = len(segments)
        return doc

    def add_text(self, filename: str, text: str, source_root: Path, target_chars: int) -> Document | None:
        if not text:
            return None
        source_root.mkdir(parents=True, exist_ok=True)
        safe_name = f"{sha256_text(text)[:12]}_{Path(filename).name}"
        path = source_root / safe_name
        path.write_text(text, encoding="utf-8")
        return self.add_file(path, source_root, target_chars)

    def delete_document(self, document_id: int) -> bool:
        doc = self.documents.pop(document_id, None)
        if not doc:
            return False
        self._hash_to_doc.pop(doc.file_hash, None)
        segment_ids = [segment_id for segment_id, segment in self.segments.items() if segment.document_id == document_id]
        for segment_id in segment_ids:
            self.segments.pop(segment_id, None)
        parent_ids = [parent_id for parent_id, parent in self.parent_segments.items() if parent.document_id == document_id]
        for parent_id in parent_ids:
            self.parent_segments.pop(parent_id, None)
        return True

    def reprocess_document(self, document_id: int, root: Path, target_chars: int) -> Document | None:
        existing = self.get_document(document_id)
        if not existing:
            return None
        path = Path(existing.file_path)
        if not path.exists():
            return None
        self.delete_document(document_id)
        return self.add_file(path, root, target_chars)

    def list_documents(self, limit: int = 50, offset: int = 0) -> list[Document]:
        return list(self.documents.values())[offset : offset + limit]

    def get_document(self, document_id: int) -> Document | None:
        return self.documents.get(document_id)

    def get_segments_for_document(self, document_id: int) -> list[Segment]:
        return [s for s in self.segments.values() if s.document_id == document_id]

    def get_parent_segment(self, parent_id: int | None) -> ParentSegment | None:
        return self.parent_segments.get(parent_id) if parent_id else None

    def get_parent_segments_for_document(self, document_id: int) -> list[ParentSegment]:
        return [s for s in self.parent_segments.values() if s.document_id == document_id]


@lru_cache
def get_document_store() -> DocumentStore:
    return DocumentStore()
