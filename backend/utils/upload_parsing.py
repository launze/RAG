from __future__ import annotations

from io import BytesIO
from pathlib import Path

from backend.utils.text_processing import normalize_text


SUPPORTED_UPLOAD_SUFFIXES = {".md", ".txt", ".docx", ".xlsx"}


def parse_uploaded_document(filename: str, raw: bytes) -> tuple[str, str]:
    suffix = Path(filename).suffix.lower()
    if suffix in {".md", ".txt"}:
        return decode_text(raw), suffix
    if suffix == ".docx":
        return parse_docx(raw), ".md"
    if suffix == ".xlsx":
        return parse_xlsx(raw), ".md"
    raise ValueError("Only .md, .txt, .docx and .xlsx files are supported")


def decode_text(raw: bytes) -> str:
    for encoding in ("utf-8-sig", "utf-8", "gb18030"):
        try:
            return normalize_text(raw.decode(encoding))
        except UnicodeDecodeError:
            continue
    return normalize_text(raw.decode("utf-8", errors="ignore"))


def parse_docx(raw: bytes) -> str:
    try:
        from docx import Document
    except ImportError as exc:  # pragma: no cover - environment guard
        raise RuntimeError("python-docx is required to parse .docx files") from exc

    doc = Document(BytesIO(raw))
    parts: list[str] = []
    for paragraph in doc.paragraphs:
        text = paragraph.text.strip()
        if text:
            parts.append(text)
    for table in doc.tables:
        for row in table.rows:
            cells = [cell.text.strip().replace("\n", " ") for cell in row.cells if cell.text.strip()]
            if cells:
                parts.append(" | ".join(cells))
    return normalize_text("\n".join(parts))


def parse_xlsx(raw: bytes) -> str:
    try:
        from openpyxl import load_workbook
    except ImportError as exc:  # pragma: no cover - environment guard
        raise RuntimeError("openpyxl is required to parse .xlsx files") from exc

    workbook = load_workbook(BytesIO(raw), read_only=True, data_only=True)
    parts: list[str] = []
    for sheet in workbook.worksheets:
        parts.append(f"# {sheet.title}")
        for row in sheet.iter_rows(values_only=True):
            values = [format_cell(value) for value in row]
            values = [value for value in values if value]
            if values:
                parts.append(" | ".join(values))
    return normalize_text("\n".join(parts))


def format_cell(value) -> str:
    if value is None:
        return ""
    return str(value).strip()
