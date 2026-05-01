from backend.schemas.retrieval import RetrievalRequest
from backend.services.retrieval.logs import clear_retrieval_logs, list_retrieval_logs, record_retrieval_log
from backend.services.document_pipeline.pipeline import get_document_store
from backend.services.retrieval.multi_path import retriever


def test_search_debug_returns_shape():
    store = get_document_store()
    store._loaded = True
    response = retriever.search_debug(RetrievalRequest(query="申报期限", top_k=3))
    assert response.query == "申报期限"
    assert isinstance(response.path_details, dict)
    assert response.total_candidates >= 0


def test_retrieval_log_records_debug_response():
    clear_retrieval_logs()
    response = retriever.search_debug(RetrievalRequest(query="申报期限", top_k=3))
    item = record_retrieval_log(response)
    logs = list_retrieval_logs()
    assert item["query"] == "申报期限"
    assert logs["total"] == 1
    assert logs["items"][0]["final_segment_ids"] == [segment.segment_id for segment in response.final_segments]
