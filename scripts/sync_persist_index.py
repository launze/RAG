import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.config import get_settings
from backend.db.session import AsyncSessionLocal, init_db
from backend.services.document_pipeline.persistence import sync_store_to_database
from backend.services.document_pipeline.pipeline import get_document_store
from backend.services.retrieval.es_search import index_store
from backend.services.weaviate_service import index_store_vectors


async def main() -> None:
    settings = get_settings()
    store = get_document_store()
    store.load_from_directory(settings.source_dir_path, max_files=None, force=True)
    print(f"loaded documents={len(store.documents)} segments={len(store.segments)}")

    await init_db()
    async with AsyncSessionLocal() as session:
        db_result = await sync_store_to_database(session, store)
    print(f"postgres documents={db_result['documents']} segments={db_result['segments']}")

    es_result = await index_store(store)
    print(f"elasticsearch indexed={es_result.get('indexed', 0)} errors={len(es_result.get('errors', []))}")

    try:
        vector_result = await index_store_vectors(store)
        print(
            "weaviate "
            f"summary_vectors={vector_result.get('summary_vectors', 0)} "
            f"text_vectors={vector_result.get('text_vectors', 0)}"
        )
    except Exception as exc:
        print(f"weaviate skipped error={exc}")


if __name__ == "__main__":
    asyncio.run(main())
