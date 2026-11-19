import json
from pathlib import Path

import pytest
from allin_core.text_search import text_search
from allin_persistence.text_search import search_array_condition, search_condition
from sqlalchemy import JSON, create_engine, literal, select
from sqlalchemy.orm import Session

CASES = json.loads((Path(__file__).parents[1] / "fixtures/text-search.json").read_text("utf-8"))


@pytest.mark.parametrize("case", CASES)
def test_shared_search_contract_in_memory_and_sql(case):
    assert text_search(case["query"]).matches(case["value"]) == case["matches"]
    with create_engine("sqlite://").connect() as connection:
        found = connection.scalar(
            select(literal(True)).where(search_condition(literal(case["value"]), case["query"]))
        )
        assert bool(found) == case["matches"]


def test_exact_identifiers_are_unchanged_and_patterns_match_individual_fields():
    assert text_search("12", exact=True).matches("12")
    assert not text_search("12", exact=True).matches("123")
    assert text_search("12*", exact=True).matches("123")
    assert text_search("*MOTOR*").matches_fields([None, "ACEITE MOTOR"])
    assert text_search("0108*").matches_fields(["ACEITE", "0108.N"], joined=True)
    assert text_search("ACEITE MOTOR").matches_fields(["ACEITE", "MOTOR"], joined=True)
    assert not text_search("ACEITE*MOTOR").matches_fields(["ACEITE", "MOTOR"], joined=True)


def test_repeated_wildcards_do_not_use_backtracking():
    assert not text_search("*A" * 200 + "*B").matches("A" * 10000)


def test_json_codes_match_one_element_without_crossing_array_boundaries():
    with Session(create_engine("sqlite://")) as session:
        values = literal({"codes": ["0108.N", "0201.U"]}, type_=JSON)["codes"]
        assert session.scalar(
            select(literal(True)).where(search_array_condition(values, "0108*", session))
        )
        assert not session.scalar(
            select(literal(True)).where(search_array_condition(values, "0108*0201*", session))
        )
