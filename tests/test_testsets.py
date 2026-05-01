from backend.api.v1.endpoints import testsets


def test_curated_testset_uses_realistic_question_metadata():
    testsets.generate_items(limit=8)

    assert len(testsets._TESTSET) == 8
    assert any(item["task_type"] == "no_tool" for item in testsets._TESTSET)
    assert any(item["expected_tool"] == "knowledge_query" for item in testsets._TESTSET)
    assert all(" 中关于 " not in item["question"] for item in testsets._TESTSET)


def test_no_tool_questions_are_not_marked_evaluable():
    testsets.generate_items(limit=8)

    no_tool_items = [item for item in testsets._TESTSET if item["expected_tool"] == "none"]

    assert no_tool_items
    assert all(item["expected_segment_id"] is None for item in no_tool_items)
    assert all(item["evaluable"] is False for item in no_tool_items)
