import json
from pathlib import Path

import pytest
from allin_core.text_search import TextSearch, text_search
from allin_persistence.text_search import (
    search_array_condition,
    search_condition,
    search_fields_condition,
    search_json_values_condition,
)
from sqlalchemy import JSON, String, cast, create_engine, literal, select
from sqlalchemy.dialects.postgresql import JSONB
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
    assert not text_search("ACEITE MOTOR").matches_fields(["ACEITE", "MOTOR"])
    assert not text_search("ACEITE*MOTOR").matches_fields(["ACEITE", "MOTOR"], joined=True)


def test_sql_exact_search_retains_identifier_wildcards():
    with create_engine("sqlite://").connect() as connection:
        identifier = literal("123")
        exact = search_condition(identifier, "12", exact=True)
        wildcard = search_condition(identifier, "12*", exact=True)
        assert connection.scalar(select(literal(True)).where(exact)) is None
        assert connection.scalar(select(literal(True)).where(wildcard)) is True


def test_pattern_preserves_trailing_tildes_and_escaped_suffixes():
    assert text_search("ACEITE~").matches("FILTRO ACEITE~")
    assert not text_search("ACEITE~").matches("FILTRO ACEITE")
    assert text_search("A~Z").matches("A~Z")
    assert not text_search("A~Z").matches("AZ")
    assert text_search("A*~*Z").matches("A MOTOR *Z")
    assert not text_search("A*~*Z").matches("A MOTOR Z")


def test_repeated_wildcards_do_not_use_backtracking():
    assert not text_search("*A" * 200 + "*B").matches("A" * 10000)


def test_pattern_constructed_with_one_fragment_matches_its_prefix():
    assert TextSearch(("AB",), wildcard=True).matches("ABC")


@pytest.mark.parametrize(
    ("fields", "query", "expected"),
    [
        ((None, "ACEITE", "MOTOR"), "aceite motor", True),
        (("ACEITE", "MOTOR", None), "aceite motor", True),
        (("ACEITE", None, "MOTOR"), "aceite  motor", True),
        (("ACEITE", None, "MOTOR"), "aceite motor", False),
        (("ACEITE", "MOTOR", None), "aceite aceite", False),
        ((None, "ACEITE", "MOTOR"), "aceite*motor", False),
        ((None, "ACEITE", "MOTOR"), "mot*", True),
    ],
)
def test_joined_search_matches_core_when_a_field_is_missing(fields, query, expected):
    assert text_search(query).matches_fields(fields, joined=True) is expected
    columns = [literal(value, type_=String) for value in fields]
    with create_engine("sqlite://").connect() as connection:
        condition = search_fields_condition(columns, query, joined=True)
        statement = select(literal(True)).where(condition)
        assert bool(connection.scalar(statement)) is expected


def test_search_fields_keeps_words_in_separate_fields_by_default():
    columns = [literal("ACEITE"), literal("MOTOR")]
    with create_engine("sqlite://").connect() as connection:
        condition = search_fields_condition(columns, "aceite motor")
        assert connection.scalar(select(literal(True)).where(condition)) is None


def test_json_codes_match_one_element_without_crossing_array_boundaries():
    with Session(create_engine("sqlite://")) as session:
        values = literal({"codes": ["0108.N", "0201.U"]}, type_=JSON)["codes"]
        assert session.scalar(
            select(literal(True)).where(search_array_condition(values, "0108*", session))
        )
        assert not session.scalar(
            select(literal(True)).where(search_array_condition(values, "0108*0201*", session))
        )


def test_accents_match_in_joined_columns_and_individual_json_array_items():
    fields = (None, "órgano", "Mañana")
    query = "ÓRGANO MAÑANA"
    columns = [literal(value, type_=String) for value in fields]
    values = literal({"codes": ["árbol.ñ", "FILTRO MOTOR"]}, type_=JSON)["codes"]
    with Session(create_engine("sqlite://")) as session:
        assert (
            bool(
                session.scalar(
                    select(literal(True)).where(
                        search_fields_condition(columns, query, joined=True)
                    )
                )
            )
            is text_search(query).matches_fields(fields, joined=True)
            is True
        )
        assert session.scalar(
            select(literal(True)).where(search_condition(columns[1], "ÓRGANO", exact=True))
        )
        assert session.scalar(
            select(literal(True)).where(search_array_condition(values, "ÁRBOL*.Ñ", session))
        )
        assert not session.scalar(
            select(literal(True)).where(search_array_condition(values, "*árbol*motor*", session))
        )


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("órgano*", True),
        ("0.00000001", True),
        ("*e-08", False),
        ("9223372036854775809", True),
        ("*0.0000", True),
        ("-0.0000", False),
        ("true", True),
        ("órgano*true", False),
        ("etiqueta", False),
        ("null", False),
    ],
)
def test_json_evidence_matches_unicode_and_unexponentiated_numeric_scalars(query, expected):
    with Session(create_engine("sqlite://")) as session:
        values = literal(
            '{"etiqueta":["órgano",true,1e-8,9223372036854775809,null],"zero":-0.0000}'
        )
        if session.get_bind().dialect.name == "postgresql":
            values = cast(values, JSONB)
        condition = search_json_values_condition(values, query, session)
        assert bool(session.scalar(select(literal(True)).where(condition))) is expected


def test_sqlite_search_functions_can_index_text_and_json_expressions():
    with create_engine("sqlite://").begin() as connection:
        connection.exec_driver_sql("CREATE TABLE evidence (label text, details text)")
        connection.exec_driver_sql(
            "CREATE INDEX ix_evidence_label ON evidence (allin_search_upper(label))"
        )
        connection.exec_driver_sql(
            "CREATE INDEX ix_evidence_details ON evidence (allin_json_matches(details, 'QA*'))"
        )
        connection.exec_driver_sql(
            "INSERT INTO evidence VALUES ('Motor', '[\"QA-FILTRO\"]'), ('Bomba', '[]')"
        )
        matched = connection.exec_driver_sql(
            "SELECT label FROM evidence WHERE allin_search_upper(label) = 'MOTOR' "
            "AND allin_json_matches(details, 'QA*') = 1"
        ).scalars()
        assert list(matched) == ["Motor"]
