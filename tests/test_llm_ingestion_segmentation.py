import asyncio

from backend.services.document_pipeline.llm_ingestion import (
    NumberedSentence,
    batch_sentences,
    normalize_batch_result,
    number_sentences,
    process_batch_with_fallback,
    sentence_marker,
)


def test_number_sentences_uses_document_global_numbers():
    sentences = number_sentences("# 标题\n第一条 内容一。内容二；内容三。")

    assert [item.no for item in sentences] == list(range(1, len(sentences) + 1))
    assert sentence_marker(sentences[0].no) == "§SENT_1§"
    assert any("第一条" in item.text for item in sentences)


def test_batch_sentences_preserves_global_sentence_numbers():
    sentences = [NumberedSentence(no=i, text=f"句子{i}" * 20) for i in range(1, 8)]
    batches = batch_sentences(sentences)

    flattened_numbers = [sentence.no for batch in batches for sentence in batch]
    assert flattened_numbers == [1, 2, 3, 4, 5, 6, 7]


def test_normalize_batch_result_filters_relative_numbers_and_fills_missing():
    batch = [NumberedSentence(no=i, text=f"第{i}句") for i in range(41, 44)]
    parsed = {
        "parent_segments": [
            {
                "parent_key": "P1",
                "sentence_numbers": ["§SENT_41§", 42, 43],
                "title": "父段",
                "summary": "父段摘要",
                "keywords": ["检疫"],
                "tags": [],
            }
        ],
        "child_segments": [
            {
                "parent_key": "P1",
                "sentence_numbers": ["§SENT_41§", 42],
                "summary": "前两句",
                "keywords": ["检疫"],
                "tags": [],
            }
        ]
    }

    normalized = normalize_batch_result(parsed, batch, batch_index=3)

    assert normalized["parent_segments"][0]["parent_key"] == "B3:P1"
    assert [segment["sentence_numbers"] for segment in normalized["segments"]] == [[41, 42], [43]]
    assert normalized["segments"][1]["segmentation_status"] == "fallback"
    assert normalized["segments"][1]["parent_key"].startswith("B3:")


def test_normalize_batch_result_requires_parent_child_segments():
    batch = [NumberedSentence(no=i, text=f"第{i}句") for i in range(10, 13)]
    parsed = {"chunks": [{"start": "§SENT_10§", "end": "§SENT_12§", "title": "整体", "tags": "监管"}]}

    try:
        normalize_batch_result(parsed, batch, batch_index=1)
    except ValueError as exc:
        assert "parent_segments and child_segments" in str(exc)
    else:
        raise AssertionError("old chunks format should not be accepted")


def test_process_batch_with_fallback_when_llm_fails(monkeypatch):
    async def fail_enrich(*args, **kwargs):
        raise RuntimeError("llm down")

    monkeypatch.setattr("backend.services.document_pipeline.llm_ingestion.enrich_batch_with_llm", fail_enrich)
    batch = [NumberedSentence(no=1, text="第一句。"), NumberedSentence(no=2, text="第二句。")]

    result, trace = asyncio.run(process_batch_with_fallback("x.md", batch, [], 1, 1))

    assert trace["status"] == "fallback"
    assert result["segments"][0]["sentence_numbers"] == [1, 2]
    assert result["segments"][0]["segmentation_status"] == "fallback"
