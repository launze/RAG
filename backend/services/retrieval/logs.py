from collections import deque
from datetime import UTC, datetime
from itertools import count

from backend.schemas.retrieval import RetrievalDebugResponse


_ids = count(1)
_logs: deque[dict] = deque(maxlen=500)


def record_retrieval_log(response: RetrievalDebugResponse) -> dict:
    item = {
        "id": next(_ids),
        "query": response.query,
        "path_results": {
            path_name: {
                "count": path.count,
                "time_ms": path.time_ms,
                "segment_ids": [segment.segment_id for segment in path.segments],
            }
            for path_name, path in response.path_details.items()
        },
        "final_segment_ids": [segment.segment_id for segment in response.final_segments],
        "total_candidates": response.total_candidates,
        "unique_candidates": response.unique_candidates,
        "timing": response.timing,
        "candidate_strategy": response.candidate_strategy,
        "debug_trace": response.debug_trace,
        "created_at": datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z"),
    }
    _logs.appendleft(item)
    return item


def list_retrieval_logs(limit: int = 50, offset: int = 0) -> dict:
    items = list(_logs)
    return {"items": items[offset : offset + limit], "total": len(items)}


def clear_retrieval_logs() -> None:
    _logs.clear()
