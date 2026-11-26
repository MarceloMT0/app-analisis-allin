import pytest
from allin_persistence import RepeatedOutputQuotaPolicy
from sqlalchemy import select
from test_compatibility_api import db as db
from test_compatibility_api import request

BASE = "/preventivos/componentes"


@pytest.mark.parametrize("mode", ["omitted", "omitted-with-version", "explicit-empty", "stale"])
def test_group_edit_changes_consumption_only_when_the_client_submits_it(db, mode):
    factory, _, _ = db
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
    if mode != "omitted":
        body["expected_output_quota_versions"] = original_versions if mode != "stale" else {}
    if mode == "explicit-empty":
        body["output_quota_policies"] = []

    result = request("POST", BASE + "/agrupados/correccion", json=body)
    if mode == "stale":
        assert result.status_code == 409, result.text
        detail = request("GET", BASE + "/agrupados/detalle", params={"component": "ACEITE MOTOR"})
        assert detail.json()["group"]["codes"] == body["expected_codes"]
    else:
        assert result.status_code == 200, result.text
        assert result.json()["group"]["codes"] == body["codes"]
        assert result.json()["output_quota_policies"] == (
            [] if mode == "explicit-empty" else policies
        )
    with factory() as session:
        current = list(session.scalars(select(RepeatedOutputQuotaPolicy)))
        expected_versions = {
            family: version + (mode == "explicit-empty")
            for family, version in original_versions.items()
        }
        assert {row.family: row.version for row in current} == expected_versions
        assert all(row.is_active == (mode != "explicit-empty") for row in current)
