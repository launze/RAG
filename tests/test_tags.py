from backend.api.v1.endpoints.tags import attach_relation_counts


def test_attach_relation_counts_rolls_up_descendants_without_duplicates():
    tree = {
        "dimensions": [
            {
                "code": "business_domain",
                "count": 3,
                "children": [
                    {
                        "id": 1,
                        "name": "父标签",
                        "children": [
                            {"id": 2, "name": "子标签一", "children": []},
                            {"id": 3, "name": "子标签二", "children": []},
                        ],
                    }
                ],
            }
        ]
    }

    counted = attach_relation_counts(tree, {1: {10}, 2: {10, 11}, 3: {12}})
    parent = counted["dimensions"][0]["children"][0]

    assert parent["direct_count"] == 1
    assert parent["count"] == 3
    assert counted["dimensions"][0]["tag_count"] == 3
    assert counted["dimensions"][0]["match_count"] == 3
