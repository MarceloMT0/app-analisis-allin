from allin_api.main import app


def test_public_pagination_starts_at_zero_and_requires_a_positive_page_size():
    paginated = 0
    for path, operations in app.openapi()["paths"].items():
        for method, operation in operations.items():
            query = {
                param["name"]: param["schema"]
                for param in operation.get("parameters", ())
                if param["in"] == "query"
            }
            context = f"{method.upper()} {path}"
            if "offset" in query:
                assert query["offset"]["minimum"] == 0, context
                assert query["offset"]["default"] == 0, context
            if "limit" in query:
                limit = query["limit"]
                assert limit["minimum"] == 1, context
                assert 1 <= limit["default"] <= limit["maximum"], context
            if "offset" in query or "limit" in query:
                paginated += 1
    assert paginated > 0
