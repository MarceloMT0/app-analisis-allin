import pytest
from allin_persistence import RepeatedOutputQuotaPolicy
from sqlalchemy import event, select
from test_compatibility_api import db as db
from test_compatibility_api import request

BASE = "/preventivos/componentes"


@pytest.mark.parametrize(
    "mode",
    [
        "omitted",
        "omitted-with-version",
        "explicit-empty",
        "replaced",
        "stale",
        "item-stale",
        "first",
    ],
)
def test_group_edit_changes_consumption_only_when_the_client_submits_it(db, mode):
    factory, _, _ = db
    policies = []
    if mode != "first":
        consumption = request(
            "PUT",
            BASE + "/mesa/consumo",
            json={
                "component": "ACEITE MOTOR",
                "policy_type": "installed_units",
                "unit": "UND",
                "quota_quantity": 2,
                "expected_versions": {},
            },
        )
        assert consumption.status_code == 200, consumption.text
        policies = consumption.json()["output_quota_policies"]
        assert policies
    body = {
        "current_component": "ACEITE MOTOR",
        "component": "ACEITE MOTOR",
        "system": "MOTOR",
        "codes": ["OIL10", "OIL15"],
        "expected_codes": ["OIL10", "OIL15", "OTHER"],
        "classification_versions": {"OIL10": None, "OIL15": None, "OTHER": None},
        "recalculate": False,
    }
    original_versions = {row["family"]: row["version"] for row in policies}
    if mode not in {"omitted", "explicit-empty"}:
        body["expected_output_quota_versions"] = original_versions if mode != "stale" else {}
    if mode == "explicit-empty":
        body["output_quota_policies"] = []
    if mode in {"replaced", "item-stale"}:
        body["output_quota_policies"] = [
            {
                "family": row["family"],
                "policy_type": row["policy_type"],
                "unit": row["unit"],
                "window_km": row["window_km"],
                "quota_quantity": 3,
                "expected_version": row["version"] + (mode == "item-stale"),
            }
            for row in policies
        ]

    if mode == "first":
        body["output_quota_policies"] = [
            {
                "family": "MISMA FAMILIA",
                "policy_type": "installed_units",
                "unit": "UND",
                "window_km": 15000,
                "quota_quantity": 3,
            }
        ]

    quota_statements = []

    def capture_quota_statements(conn, cursor, statement, parameters, context, executemany):
        if RepeatedOutputQuotaPolicy.__tablename__ in statement:
            quota_statements.append(statement.split()[0].upper())

    engine = factory.kw["bind"]
    event.listen(engine, "before_cursor_execute", capture_quota_statements)
    try:
        result = request("POST", BASE + "/agrupados/correccion", json=body)
    finally:
        event.remove(engine, "before_cursor_execute", capture_quota_statements)
    if mode in {"stale", "item-stale"}:
        assert result.status_code == 409, result.text
        detail = request("GET", BASE + "/agrupados/detalle", params={"component": "ACEITE MOTOR"})
        assert detail.json()["group"]["codes"] == body["expected_codes"]
    else:
        assert result.status_code == 200, result.text
        assert result.json()["group"]["codes"] == body["codes"]
        result_policies = result.json()["output_quota_policies"]
        if mode in {"replaced", "first"}:
            assert {row["family"]: row["quota_quantity"] for row in result_policies} == {
                "MISMA FAMILIA": 3,
            }
        else:
            assert result_policies == ([] if mode == "explicit-empty" else policies)
    with factory() as session:
        current = list(session.scalars(select(RepeatedOutputQuotaPolicy)))
        expected_versions = {
            family: version + (mode in {"explicit-empty", "replaced"})
            for family, version in original_versions.items()
        }
        if mode == "first":
            expected_versions = {"MISMA FAMILIA": 1}
        assert {row.family: row.version for row in current} == expected_versions
        assert all(row.is_active == (mode != "explicit-empty") for row in current)
    if mode == "omitted":
        assert quota_statements == ["SELECT"]
