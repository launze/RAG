import hashlib
import re
from dataclasses import dataclass, field

from backend.utils.text_processing import extract_keywords


ARTICLE_RE = re.compile(r"(第[一二三四五六七八九十百千万零〇\d]+条)")


@dataclass
class ParentSegment:
    id: int
    stable_id: str
    document_id: int
    parent_index: int
    title: str | None
    summary: str
    keywords: list[str]
    original_text: str
    section_path: str | None = None
    article_no: str | None = None
    char_count: int = 0
    content_hash: str = ""
    sentence_start: int | None = None
    sentence_end: int | None = None
    metadata: dict = field(default_factory=dict)


@dataclass
class Segment:
    id: int
    stable_id: str
    document_id: int
    parent_id: int | None
    segment_index: int
    original_text: str
    summary: str
    keywords: list[str]
    section_path: str | None = None
    article_no: str | None = None
    char_count: int = 0
    content_hash: str = ""
    metadata: dict = field(default_factory=dict)


def split_document(document_id: int, file_hash: str, text: str, target_chars: int = 900) -> list[Segment]:
    chunks = split_by_articles(text, target_chars)
    segments: list[Segment] = []
    for index, chunk in enumerate(chunks, start=1):
        article = ARTICLE_RE.search(chunk)
        content_hash = hashlib.sha256(chunk.encode("utf-8")).hexdigest()
        stable_id = f"{file_hash[:16]}:child:{index:04d}:{content_hash[:12]}"
        summary = build_summary(chunk)
        segments.append(
            Segment(
                id=0,
                stable_id=stable_id,
                document_id=document_id,
                parent_id=None,
                segment_index=index,
                original_text=chunk,
                summary=summary,
                keywords=extract_keywords(chunk),
                section_path=article.group(1) if article else None,
                article_no=article.group(1) if article else None,
                char_count=len(chunk),
                content_hash=content_hash,
            )
        )
    return segments


def split_by_articles(text: str, target_chars: int) -> list[str]:
    parts = re.split(r"(?=第[一二三四五六七八九十百千万零〇\d]+条)", text)
    chunks: list[str] = []
    current = ""
    for part in parts:
        part = part.strip()
        if not part:
            continue
        if current and len(current) + len(part) > target_chars:
            chunks.append(current.strip())
            current = part
        else:
            current = f"{current}\n{part}".strip()
    if current:
        chunks.append(current.strip())
    if not chunks and text:
        chunks = [text[i : i + target_chars] for i in range(0, len(text), target_chars)]
    return chunks


def build_summary(text: str) -> str:
    one_line = re.sub(r"\s+", " ", text).strip()
    return one_line[:180] + ("..." if len(one_line) > 180 else "")
