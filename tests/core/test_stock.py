from decimal import Decimal

import pytest
from allin_core.stock import (
    build_scope,
    compatible_alternatives,
    normalize_positions,
    stock_balance,
    stock_product_code,
)


def position(quantity=6, code="P.N", warehouse="A", sector="1", unit="UN", row_number=2):
    return {
        "row_number": row_number,
        "quantity": str(quantity),
        "payload": {
            "Producto": code,
            "Descripción": "Producto",
            "Unidad": unit,
            "Depósito": warehouse,
            "Sector": sector,
        },
    }


def need(quantity=10, additional=0, code="P.N", unit="UN"):
    return dict(
        code=code,
        unit=unit,
        total_quantity=str(quantity),
        preventive_quantity=str(quantity),
        additional_quantity=additional,
        component="C",
        system="",
        description="Producto",
        padron="805",
        unit_price="2",
    )


@pytest.mark.parametrize(
    ("stock", "shortage", "remaining", "state"),
    [(6, "4", "0", "shortage"), (12, "0", "2", "covered"), (0, "10", "0", "shortage")],
)
def test_balance_zero_and_surplus(stock, shortage, remaining, state):
    rows = normalize_positions([position(stock)], {})
    item = build_scope(rows, [need()], {"kind": "all"})["coverage"][0]
    assert (item["shortage"], item["remaining"], item["state"]) == (shortage, remaining, state)
    assert Decimal(item["shortage_cost"]) == Decimal(shortage) * 2


def test_absence_partial_report_and_ambiguous_negative_are_not_zero():
    assert build_scope([], [need()], {"kind": "partial"})["coverage"][0]["stock"] is None
    assert build_scope([], [need()], {"kind": "all"})["coverage"][0]["stock"] == "0"
    duplicated = normalize_positions([position(), position(row_number=3)], {})
    assert len(duplicated) == 2
    assert all(p["issues"] == ["duplicate"] for p in duplicated)
    assert build_scope(duplicated, [need()], {"kind": "all"})["coverage"][0]["state"] == "review"
    rows = normalize_positions([position(-1), position(12, sector="2")], {})
    assert stock_balance(rows, "P.N", "UN", True) == (None, ["negative"])
    assert (
        build_scope(normalize_positions([position()], {}), [need()], {"kind": "partial"})[
            "coverage"
        ][0]["stock"]
        is None
    )


def test_location_issue_does_not_contaminate_another_warehouse():
    rows = normalize_positions([position(), position(-3, warehouse="B")], {})
    assert build_scope(rows, [need()], {"kind": "all"}, "A")["coverage"][0]["shortage"] == "4"
    assert build_scope(rows, [need()], {"kind": "all"})["coverage"][0]["stock"] is None
    assert (
        build_scope(rows, [need()], {"kind": "warehouse", "warehouse": "A"})["coverage"][0]["stock"]
        is None
    )


def test_conversion_and_one_rounding_after_grouping():
    rows = normalize_positions([position("3.785411784", unit="L")], {})
    assert stock_balance(rows, "P.N", "GLN", True)[0] == 1
    bad = normalize_positions([position(10, unit="BALDE")], {})
    assert stock_balance(bad, "P.N", "GLN", True) == (None, ["unit"])
    item = build_scope([], [need("0.6"), need("0.6")], {"kind": "all"})["coverage"][0]
    assert item["prepare"] == "2" and item["shortage"] == "2"


def test_partial_demand_never_reports_complete_coverage():
    rows = normalize_positions([position(100)], {})
    result = build_scope(rows, [need(10, additional=None)], {"kind": "all"})
    assert result["coverage"][0]["state"] == "review"
    assert result["coverage"][0]["partial"]
    assert result["review"][0]["reason_code"] == "partial"


def test_zero_known_demand_is_skipped_but_unknown_additional_need_stays_visible():
    rows = normalize_positions([position(100)], {})
    complete = build_scope(rows, [need(0, additional=0)], {"kind": "all"})
    partial = build_scope(rows, [need(0, additional=None)], {"kind": "all"})
    assert complete["coverage"] == []
    assert partial["coverage"][0]["state"] == "review"
    assert partial["review"][0]["reason_code"] == "partial"


def test_small_positive_liquid_shortage_keeps_its_fractional_quantity():
    rows = normalize_positions([position("1.5", unit="L")], {})
    coverage = build_scope(rows, [need("1.75", unit="L")], {"kind": "all"})["coverage"]
    assert coverage[0]["shortage"] == "0.25"
    assert coverage[0]["state"] == "shortage"


def test_repaired_and_used_inventory_never_automatically_cover_new_product():
    rows = normalize_positions([position(6), position(4, code="P.R"), position(5, code="P.U")], {})
    result = build_scope(rows, [need()], {"kind": "all"})
    assert result["coverage"][0]["shortage"] == "4"
    assert {p["condition"] for p in result["inventory"]} == {"Nuevo", "Reparado", "Usado"}


def test_incompatible_units_and_unknown_quantities_preserve_pending_needs():
    result = build_scope([], [need(code=""), {**need(), "total_quantity": None}], {"kind": "all"})
    assert result["coverage"] == [] and len(result["review"]) == 2


def test_repaired_alternative_is_compatible_per_destination_and_not_allocated():
    catalog = {
        "P.R": {
            "is_active": True,
            "status": "correct",
            "effective_component": "C",
            "effective_system": "",
        },
        "P.U": {
            "is_active": True,
            "status": "correct",
            "effective_component": "C",
            "effective_system": "",
        },
    }
    positions = normalize_positions(
        [position(6), position(4, code="P.R"), position(7, code="P.U")], catalog
    )
    needs = [need(5), {**need(5), "padron": "806"}]
    result = build_scope(positions, needs, {"kind": "all"})
    policies = [
        {
            "code": "P.R",
            "component": "C",
            "system": "",
            "active": True,
            "alternatives": [[{"attribute": "engine_make", "values": ["FPT"]}]],
        }
    ]
    profiles = {
        p: {"fields": {"engine_make": {"value_id": engine, "value": engine, "state": "known"}}}
        for p, engine in [("805", "FPT"), ("806", "CUMMINS")]
    }
    alternatives = compatible_alternatives(
        result["coverage"], positions, needs, catalog, policies, profiles, True
    )
    assert len(alternatives) == 1
    assert alternatives[0]["code"] == "P.R" and alternatives[0]["compatible_buses"] == ["805"]
    assert alternatives[0]["stock"] == "4"
    assert result["coverage"][0]["shortage"] == "4"


def test_compatible_stock_is_shared_but_converted_for_each_demand_unit():
    catalog = {"P.R": {"is_active": True, "status": "correct", "effective_component": "C"}}
    positions = normalize_positions([position("3.785411784", code="P.R", unit="L")], catalog)
    needs = [need("1", unit="GLN"), need("1", unit="L")]
    coverage = build_scope(positions, needs, {"kind": "all"})["coverage"]
    policies = [
        {
            "code": "P.R",
            "component": "C",
            "system": "",
            "active": True,
            "alternatives": [[{"attribute": "padron", "values": ["805"]}]],
        }
    ]
    profiles = {"805": {"fields": {"padron": {"state": "known", "value_id": "805"}}}}
    alternatives = compatible_alternatives(
        coverage, positions, needs, catalog, policies, profiles, True
    )
    assert [(row["target_unit"], Decimal(row["stock"])) for row in alternatives] == [
        ("GLN", Decimal(1)),
        ("L", Decimal("3.785411784")),
    ]


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("26040034N", "2604.0034.N"),
        (" 30050249r ", "3005.0249.R"),
        ("34030008U", "3403.0008.U"),
        ("0103.0019.N", "0103.0019.N"),
        ("0502040010", "0502040010"),
        ("02034", "02034"),
        ("CUMMINS6", "CUMMINS6"),
        (1234, "1234"),
    ],
)
def test_daily_erp_product_spelling_preserves_identity_and_condition(source, expected):
    assert stock_product_code(source) == expected


def test_compact_stock_matches_catalog_demand_and_original_is_immutable():
    source = position(6, code="26040034N")
    catalog = {
        "2604.0034.N": {
            "effective_component": "REMACHE",
            "effective_system": "FRENOS",
            "is_active": True,
        }
    }
    rows = normalize_positions([source], catalog)
    assert rows[0]["source_code"] == "26040034N"
    assert rows[0]["code"] == "2604.0034.N" and rows[0]["component"] == "REMACHE"
    assert rows[0]["raw"]["Producto"] == source["payload"]["Producto"] == "26040034N"
    result = build_scope(rows, [need(code="2604.0034.N")], {"kind": "all"})
    assert result["coverage"][0]["shortage"] == "4"


def test_same_position_in_both_spellings_is_ambiguous_not_summed():
    rows = normalize_positions(
        [position(6, code="26040034N"), position(6, code="2604.0034.N", row_number=3)], {}
    )
    assert len(rows) == 2 and all("duplicate" in row["issues"] for row in rows)
    assert stock_balance(rows, "2604.0034.N", "UN", True) == (None, ["duplicate"])


def test_site_pool_keeps_global_demand_and_isolates_other_depot_issues():
    rows = normalize_positions(
        [
            position(6, warehouse="D001"),
            position(8, warehouse="D008"),
            position(-3, warehouse="EXTERNO"),
        ],
        {},
    )
    cogorno = build_scope(rows, [need()], {"kind": "all"}, "@site:COGORNO")["coverage"][0]
    assert cogorno["stock"] == "6" and cogorno["shortage"] == "4"
    assert cogorno["prepare"] == "10"
    berlin = build_scope(rows, [need()], {"kind": "all"}, "@site:BERLIN")["coverage"][0]
    assert berlin["stock"] == "8" and berlin["shortage"] == "2"
    no_depots = build_scope(rows, [need()], {"kind": "all"}, "@site:SEDE NUEVA")["coverage"][0]
    assert no_depots["stock"] == "0" and no_depots["shortage"] == "10"
    unassigned = build_scope(rows, [need()], {"kind": "all"}, "@site:__none__")["coverage"][0]
    assert unassigned["state"] == "review"


def test_stock_positions_preserve_erp_labels_and_exact_location_attributes():
    raw = position(6)
    raw["payload"].update(
        {
            "Descripción": "FILTRO QA",
            "Unidad": "UND",
            "Depósito": "D001",
            "Sector": "02",
            "Serie": "SERIE A",
            "Atributo": "ATRIBUTO B",
        }
    )
    (normalized,) = normalize_positions([raw], {})
    assert {
        name: normalized[name]
        for name in (
            "description",
            "source_unit",
            "warehouse",
            "sector",
            "series",
            "attribute",
            "active",
        )
    } == {
        "description": "FILTRO QA",
        "source_unit": "UND",
        "warehouse": "D001",
        "sector": "02",
        "series": "SERIE A",
        "attribute": "ATRIBUTO B",
        "active": False,
    }
    assert normalized["raw"] == raw["payload"]


@pytest.mark.parametrize(
    "kind, warehouse, sector, expected",
    [
        ("warehouse", "D001", "1", "6"),
        ("warehouse", "D001", "2", "3"),
        ("warehouse", "D008", "", None),
        ("warehouse", "@site:COGORNO", "1", "6"),
        ("warehouse", "@site:BERLIN", "", None),
        ("warehouse", "", "", None),
        ("partial", "D001", "1", None),
    ],
)
def test_complete_warehouse_capture_only_certifies_its_exact_location(
    kind, warehouse, sector, expected
):
    rows = normalize_positions(
        [
            position(6, warehouse="D001"),
            position(3, warehouse="D001", sector="2"),
            position(8, warehouse="D008"),
        ],
        {},
    )
    (result,) = build_scope(rows, [need()], {"kind": kind, "warehouse": "D001"}, warehouse, sector)[
        "coverage"
    ]
    assert result["stock"] == expected
    assert result["state"] == ("unknown" if expected is None else "shortage")


def test_invalid_demand_keeps_its_diagnostic_and_price_requires_all_rows_to_agree():
    needs = [
        dict(need(-1), reason="Fuente incompleta"),
        need(code=""),
        need(unit=""),
        need(4),
        dict(need(4), unit_price=None),
    ]
    result = build_scope([], needs, {"kind": "all"})
    assert [row["reason"] for row in result["review"]] == [
        "Fuente incompleta",
        "Necesidad sin código o cantidad resueltos.",
        "Necesidad sin código o cantidad resueltos.",
    ]
    (row,) = result["coverage"]
    assert row["prepare"] == "8" and row["shortage_cost"] is None


@pytest.mark.parametrize(
    "prices, expected",
    [
        (("50", "50.0"), Decimal(100)),
        (("0", "0.0"), Decimal(0)),
        (("50", "50.000001"), None),
        (("0", None), None),
        (("Infinity", "Infinity"), None),
        (("NaN", "0"), None),
    ],
)
def test_shortage_cost_uses_agreement_of_exact_finite_prices(prices, expected):
    needs = [dict(need(1), unit_price=price) for price in prices]
    (row,) = build_scope([], needs, {"kind": "all"})["coverage"]
    assert row["shortage"] == "2"
    cost = row["shortage_cost"]
    assert (Decimal(cost) if cost is not None else None) == expected


def test_alternatives_require_positive_stock_and_a_current_compatible_code():
    active = {"is_active": True, "status": "correct", "effective_component": "C"}
    alternatives = {
        "P.N": active,
        "VALID.R": dict(active, status="corrected"),
        "INACTIVE.N": dict(active, is_active=False),
        "CONFLICT.N": dict(active, status="conflict"),
        "WRONG-SYSTEM.N": active,
        "WITHOUT-RULE.R": active,
        "ZERO.R": active,
        "NEGATIVE.N": active,
    }
    quantities = {"ZERO.R": 0, "NEGATIVE.N": -1}
    positions = normalize_positions(
        [
            position(quantities.get(code, 2), code=code, row_number=i)
            for i, code in enumerate(alternatives, start=1)
        ],
        alternatives,
    )
    needs = [need()]
    coverage = build_scope(positions, needs, {"kind": "all"})["coverage"]
    policies = [
        {
            "code": code,
            "component": "C",
            "system": "FRENOS" if code == "WRONG-SYSTEM.N" else "",
            "active": True,
            "alternatives": [[{"attribute": "padron", "values": ["805"]}]],
        }
        for code in alternatives
        if code != "WITHOUT-RULE.R"
    ]
    profile = {"805": {"fields": {"padron": {"state": "known", "value_id": "805"}}}}
    complete = compatible_alternatives(
        coverage, positions, needs, alternatives, policies, profile, True
    )
    assert [(row["code"], row["stock"], row["compatible_buses"]) for row in complete] == [
        ("VALID.R", "2", ["805"]),
    ]
    partial = compatible_alternatives(
        coverage, positions, needs, alternatives, policies, profile, False
    )
    assert partial == []
