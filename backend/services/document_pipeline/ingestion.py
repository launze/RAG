import hashlib
import re
from dataclasses import dataclass, field
from pathlib import Path

from backend.utils.text_processing import first_nonempty_line, normalize_text


META_KEYS = {
    "法规名称": "title",
    "发布部门": "issuing_authority",
    "发文字号": "regulation_number",
    "发布日期": "publish_date",
    "实施日期": "effective_date",
    "时效性": "validity_status",
    "效力级别": "effect_level",
    "法规类别": "regulation_category",
    "源地址": "source_url",
}


@dataclass
class Document:
    id: int
    filename: str
    file_path: str
    relative_path: str
    source_batch: str | None
    file_hash: str
    text: str
    title: str | None = None
    issuing_authority: str | None = None
    regulation_number: str | None = None
    publish_date: str | None = None
    effective_date: str | None = None
    validity_status: str = "未知"
    effect_level: str | None = None
    regulation_category: str | None = None
    source_url: str | None = None
    total_segments: int = 0
    status: str = "completed"
    metadata: dict = field(default_factory=dict)


def read_text_file(path: Path) -> str:
    raw = path.read_bytes()
    for encoding in ("utf-8-sig", "utf-8", "gb18030"):
        try:
            return normalize_text(raw.decode(encoding))
        except UnicodeDecodeError:
            continue
    return normalize_text(raw.decode("utf-8", errors="ignore"))


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def parse_metadata(text: str, filename: str) -> dict:
    metadata: dict[str, str] = {}
    head = "\n".join(text.splitlines()[:30])
    for cn_key, field_name in META_KEYS.items():
        match = re.search(rf"{re.escape(cn_key)}\s*[:：]\s*(.+)", head)
        if match:
            metadata[field_name] = match.group(1).strip()
    if "title" not in metadata:
        metadata["title"] = first_nonempty_line(text) or Path(filename).stem
    if "validity_status" not in metadata:
        metadata["validity_status"] = infer_validity(filename, text)
    if "regulation_number" not in metadata:
        num = re.search(r"(海关总署令第\d+号|公告\d{4}年第\d+号|署[\u4e00-\u9fff]*〔\d{4}〕\d+号)", text[:1500])
        if num:
            metadata["regulation_number"] = num.group(1)
    return metadata


def infer_validity(filename: str, text: str) -> str:
    sample = f"{filename}\n{text[:1000]}"
    if any(word in sample for word in ("废止", "失效")):
        return "已废止"
    if any(word in sample for word in ("修正", "修订", "现行有效")):
        return "现行有效"
    return "未知"


def source_batch_for(path: Path, root: Path) -> str | None:
    try:
        rel = path.relative_to(root)
    except ValueError:
        return None
    return rel.parts[0] if rel.parts and rel.parts[0].startswith("default_") else None

