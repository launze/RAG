import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.config import get_settings
from backend.services.document_pipeline.pipeline import get_document_store


def main() -> None:
    settings = get_settings()
    store = get_document_store()
    store.load_from_directory(settings.source_dir_path, max_files=None)
    print(f"documents={len(store.documents)} segments={len(store.segments)}")


if __name__ == "__main__":
    main()
