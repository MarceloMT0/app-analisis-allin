from contextlib import contextmanager
from uuid import uuid4

import pytest
from allin_persistence import (
    AuditEvent,
    ComponentClassificationOverride,
    ComponentFrequencyOverride,
    ImportedSourceRow,
    IndependentComponentPolicy,
    RecalculationJob,
    RepeatedOutputQuotaPolicy,
)
from allin_worker.compatibility import seed_oils
from sqlalchemy import event, select
from test_compatibility_api import db as db
from test_compatibility_api import request

BASE = "/preventivos/componentes"
GROUP_EDIT = BASE + "/agrupados/correccion"
GROUP_DETAIL = BASE + "/agrupados/detalle"


def group_edit_body():
    return {
        "current_component": "ACEITE MOTOR",
        "component": "ACEITE MOTOR",
        "system": "MOTOR",
        "codes": ["OIL10", "OIL15", "OTHER"],
        "expected_codes": ["OIL10", "OIL15", "OTHER"],
        "classification_versions": {"OIL10": None, "OIL15": None, "OTHER": None},
        "recalculate": False,
    }


def add_plan_usage(session, batch, row_number, family):
    session.add(
        ImportedSourceRow(
            batch_id=batch,
            source_alias="PlanComponentes",
            source_row_number=row_number,
            payload={
                "FAMILIA": family,
                "ACTIVO_PLAN": "SI",
                "CODIGO_PRODUCTO": "OIL15",
                "DESCRIPCION_ERP": "ACEITE MOTOR 15W40",
                "TIPOS_ACTIVIDAD": "CAMBIO",
                "ACTIVIDADES": "CAMBIAR ACEITE",
                "FRECUENCIA_KM": 15000,
                "MP_APLICA": "MP1",
            },
        )
    )


def create_group_consumption():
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
    return consumption.json()["output_quota_policies"]


@contextmanager
def capture_quota_statements(factory):
    statements = []

    def capture(conn, cursor, statement, parameters, context, executemany):
        if RepeatedOutputQuotaPolicy.__tablename__ in statement:
            statements.append(statement.split()[0].upper())

    engine = factory.kw["bind"]
    event.listen(engine, "before_cursor_execute", capture)
    try:
        yield statements
    finally:
        event.remove(engine, "before_cursor_execute", capture)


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
        policies = create_group_consumption()
        assert policies
    body = {**group_edit_body(), "codes": ["OIL10", "OIL15"]}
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

    with capture_quota_statements(factory) as quota_statements:
        result = request("POST", GROUP_EDIT, json=body)
    if mode in {"stale", "item-stale"}:
        assert result.status_code == 409, result.text
        detail = request("GET", GROUP_DETAIL, params={"component": "ACEITE MOTOR"})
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


@pytest.mark.parametrize("submit_policies", [False, True])
def test_group_rename_carries_existing_consumption_and_its_audit_identity(db, submit_policies):
    factory, _, _ = db
    (initial,) = create_group_consumption()
    with factory() as session:
        before_id = session.scalar(select(RepeatedOutputQuotaPolicy.id))
    body = {**group_edit_body(), "component": "LUBRICACIÓN"}
    if submit_policies:
        body["output_quota_policies"] = [
            {
                "family": initial["family"],
                "policy_type": initial["policy_type"],
                "unit": initial["unit"],
                "quota_quantity": initial["quota_quantity"],
                "window_km": initial["window_km"],
                "expected_version": initial["version"],
            }
        ]
        body["expected_output_quota_versions"] = {initial["family"]: initial["version"]}

    renamed = request("POST", GROUP_EDIT, json=body)

    assert renamed.status_code == 200, renamed.text
    assert renamed.json()["group"]["component"] == body["component"]
    (carried,) = renamed.json()["output_quota_policies"]
    assert carried["quota_quantity"] == initial["quota_quantity"]
    assert carried["version"] == initial["version"] + 1
    with factory() as session:
        (row,) = session.scalars(select(RepeatedOutputQuotaPolicy)).all()
        assert row.id == before_id
        assert row.component == body["component"]
        assert row.is_active is True
        audit = session.scalar(
            select(AuditEvent).where(
                AuditEvent.entity_type == "repeated_output_quota",
                AuditEvent.entity_id == str(row.id),
                AuditEvent.action == "output_quota_updated",
            )
        )
        assert audit.previous_values["component"] == "ACEITE MOTOR"
        assert audit.new_values["component"] == "LUBRICACIÓN"


@pytest.mark.parametrize("conflicting_policy_is_active", [False, True])
def test_group_rename_rolls_back_if_a_destination_already_owns_the_family_policy(
    db, conflicting_policy_is_active
):
    factory, _, _ = db
    (initial,) = create_group_consumption()
    body = {**group_edit_body(), "component": "LUBRICACIÓN"}
    with factory.begin() as session:
        current = session.scalar(select(RepeatedOutputQuotaPolicy))
        session.add(
            RepeatedOutputQuotaPolicy(
                component=body["component"],
                family=current.family,
                policy_type=current.policy_type,
                unit=current.unit,
                quota_quantity=5,
                window_km=current.window_km,
                reason="Política histórica del nombre de destino",
                is_active=conflicting_policy_is_active,
                created_by=current.created_by,
                updated_by=current.updated_by,
            )
        )

    rejected = request("POST", GROUP_EDIT, json=body)

    assert rejected.status_code == 409, rejected.text
    before = request("GET", GROUP_DETAIL, params={"component": body["current_component"]}).json()
    assert before["group"]["codes"] == body["expected_codes"]
    assert before["output_quota_policies"] == [initial]
    with factory() as session:
        records = {r.component: r for r in session.scalars(select(RepeatedOutputQuotaPolicy))}
        destination = records[body["component"]]
        assert destination.is_active is conflicting_policy_is_active
        assert destination.quota_quantity == 5
        assert destination.version == 1
        assert not list(session.scalars(select(ComponentClassificationOverride)))


@pytest.mark.parametrize(
    ("codes", "detail"),
    [
        (["OIL10", "   ", "OTHER"], "Los códigos deben ser únicos y válidos."),
        (["OIL10", "oil10", "OTHER"], "Los códigos deben ser únicos y válidos."),
        (["OIL10", "NO EXISTE"], "El código NO EXISTE no existe en el catálogo cargado."),
    ],
)
def test_group_edit_rejects_invalid_or_unknown_catalog_codes(db, codes, detail):
    body = {**group_edit_body(), "codes": codes}
    result = request("POST", GROUP_EDIT, json=body)

    assert result.status_code == 422, result.text
    assert result.json()["detail"] == detail
    current = request("GET", GROUP_DETAIL, params={"component": body["current_component"]})
    assert current.json()["group"]["codes"] == body["expected_codes"]


@pytest.mark.parametrize("change", ["rename", "detach", "add-another-code"])
def test_confirming_a_suggestion_cannot_bundle_other_group_edits(db, change):
    factory, _, batch = db
    with factory.begin() as session:
        for row_number, code in enumerate(("SUGGESTED", "ADDITIONAL"), start=10):
            session.add(
                ImportedSourceRow(
                    batch_id=batch,
                    source_alias="Maestro",
                    source_row_number=row_number,
                    payload={"Codigo Producto": code, "Descripcion ERP": code},
                )
            )
    body = group_edit_body()
    body["codes"].append("SUGGESTED")
    body["require_unclassified_codes"] = ["SUGGESTED"]
    if change == "rename":
        body["component"] = "NOMBRE DISTINTO"
    elif change == "detach":
        body["codes"].remove("OTHER")
    else:
        body["codes"].append("ADDITIONAL")

    result = request("POST", GROUP_EDIT, json=body)

    assert result.status_code == 422, result.text
    assert (
        result.json()["detail"] == "Asociar sugerencias solo permite añadir los códigos revisados."
    )
    current = request("GET", GROUP_DETAIL, params={"component": body["current_component"]})
    assert current.json()["group"]["codes"] == body["expected_codes"]
    suggestion = request("GET", BASE + "/SUGGESTED")
    assert suggestion.json()["item"]["status"] == "unclassified"


@pytest.mark.parametrize("assignments", [["OIL10", "oil10"], ["OTHER"]])
def test_group_variant_assignments_only_accept_unique_codes_in_the_saved_group(db, assignments):
    body = {**group_edit_body(), "codes": ["OIL10", "OIL15"]}
    variant = str(uuid4())
    body["variant_assignments"] = [
        {"code": code, "variant_id": variant, "variant_expected_version": 1} for code in assignments
    ]

    result = request("POST", GROUP_EDIT, json=body)

    assert result.status_code == 422, result.text
    assert (
        result.json()["detail"]
        == "Las variantes deben corresponder a códigos únicos del componente."
    )
    current = request("GET", GROUP_DETAIL, params={"component": body["current_component"]})
    assert current.json()["group"]["codes"] == body["expected_codes"]


def test_individual_equivalent_edit_keeps_the_primary_code_and_updates_its_version(db):
    factory, _, _ = db
    unrelated = request(
        "POST",
        BASE + "/OTHER/correccion",
        json={"component": "OTROS", "system": "MOTOR", "recalculate": False},
    )
    assert unrelated.status_code == 200, unrelated.text
    body = {
        "component": "ACEITE MOTOR",
        "system": "MOTOR",
        "equivalent_codes": [" OIL10 ", "OIL15", "  "],
        "recalculate": False,
    }
    primary = request("POST", BASE + "/OIL15/correccion", json=body)
    assert primary.status_code == 200, primary.text
    first = primary.json()
    assert first["item"]["equivalent_codes"] == ["OIL10"]
    with factory() as session:
        stored = session.scalar(
            select(ComponentClassificationOverride).where(
                ComponentClassificationOverride.code == "OIL15"
            )
        )
        assert stored.equivalent_codes == ["OIL10"]

    changed = request(
        "POST",
        BASE + "/OIL10/correccion",
        json={
            **body,
            "component": "LUBRICACIÓN",
            "expected_version": first["item"]["classification_version"],
            "equivalent_codes": ["OIL15", "OIL10"],
        },
    )

    assert changed.status_code == 200, changed.text
    assert changed.json()["classification_id"] == first["classification_id"]
    with factory() as session:
        records = {r.code: r for r in session.scalars(select(ComponentClassificationOverride))}
        assert set(records) == {"OIL15", "OTHER"}
        record = records["OIL15"]
        assert record.equivalent_codes == ["OIL10"]
        assert record.version == first["item"]["classification_version"] + 1
        assert records["OTHER"].component == "OTROS"


@pytest.mark.parametrize("detach_primary", [True, False])
def test_group_edit_splits_equivalent_codes_and_preserves_their_new_systems(db, detach_primary):
    factory, _, _ = db
    primary = request(
        "POST",
        BASE + "/OIL15/correccion",
        json={
            "component": "ACEITE MOTOR",
            "system": "MOTOR",
            "equivalent_codes": ["OIL10", "OTHER"],
            "recalculate": False,
        },
    )
    assert primary.status_code == 200, primary.text
    version = primary.json()["item"]["classification_version"]
    body = group_edit_body()
    body["classification_versions"] = dict.fromkeys(body["expected_codes"], version)
    body["codes"] = ["OIL10", "OTHER"] if detach_primary else ["OIL15"]

    saved = request("POST", GROUP_EDIT, json=body)

    assert saved.status_code == 200, saved.text
    assert saved.json()["group"]["codes"] == body["codes"]
    with factory() as session:
        rows = {r.code: r for r in session.scalars(select(ComponentClassificationOverride))}
        assert set(rows) == {"OIL15", "OIL10"}
        assert rows["OIL15"].equivalent_codes == []
        assert rows["OIL10"].equivalent_codes == ["OTHER"]
        assert rows["OIL15"].version == version + 1
        assigned, detached = ("OIL10", "OIL15") if detach_primary else ("OIL15", "OIL10")
        assert (rows[assigned].component, rows[assigned].system) == ("ACEITE MOTOR", "MOTOR")
        assert (rows[detached].component, rows[detached].system) == ("", "")


def test_group_rename_preserves_frequency_and_rejects_an_unseen_version(db):
    factory, _, batch = db
    with factory.begin() as session:
        add_plan_usage(session, batch, 20, "MISMA FAMILIA")
    body = group_edit_body()
    first = request(
        "POST",
        GROUP_EDIT,
        json={**body, "frequencies": [{"family": "MISMA FAMILIA", "frequency_km": 16000}]},
    )
    assert first.status_code == 200, first.text
    initial = first.json()["frequencies"][0]
    body["classification_versions"] = first.json()["classification_versions"]
    body["component"] = "LUBRICACIÓN"
    stale = request(
        "POST",
        GROUP_EDIT,
        json={
            **body,
            "frequencies": [
                {
                    "family": "MISMA FAMILIA",
                    "frequency_km": 18000,
                    "expected_version": initial["override_version"] + 1,
                }
            ],
        },
    )
    assert stale.status_code == 409, stale.text

    with capture_quota_statements(factory) as quota_statements:
        saved = request("POST", GROUP_EDIT, json=body)

    assert saved.status_code == 200, saved.text
    assert saved.json()["frequencies"][0]["frequency_km"] == 16000
    assert quota_statements == ["SELECT", "SELECT"]
    with factory() as session:
        rows = {row.component: row for row in session.scalars(select(ComponentFrequencyOverride))}
        assert set(rows) == {"ACEITE MOTOR", "LUBRICACIÓN"}
        assert rows["ACEITE MOTOR"].is_active is False
        assert rows["ACEITE MOTOR"].version == initial["override_version"] + 1
        assert rows["LUBRICACIÓN"].is_active is True
        assert rows["LUBRICACIÓN"].family == "MISMA FAMILIA"


def test_independent_policy_checks_version_and_preserves_its_record_on_group_rename(db):
    factory, _, _ = db
    body = group_edit_body()
    first = request(
        "POST", GROUP_EDIT, json={**body, "independent_policy": {"default_frequency_km": 18000}}
    )
    assert first.status_code == 200, first.text
    initial = first.json()["independent_policy"]
    with factory() as session:
        initial_id = session.scalar(select(IndependentComponentPolicy.id))
    body["classification_versions"] = first.json()["classification_versions"]
    body["component"] = "LUBRICACIÓN"
    policy = {"default_frequency_km": 19000, "expected_version": initial["version"] + 1}
    stale = request("POST", GROUP_EDIT, json={**body, "independent_policy": policy})
    assert stale.status_code == 409, stale.text

    policy["expected_version"] = initial["version"]
    changed = request("POST", GROUP_EDIT, json={**body, "independent_policy": policy})

    assert changed.status_code == 200, changed.text
    saved = changed.json()["independent_policy"]
    assert saved["version"] == initial["version"] + 1
    assert saved["default_frequency_km"] == 19000
    with factory() as session:
        (policy_row,) = session.scalars(select(IndependentComponentPolicy)).all()
        assert policy_row.id == initial_id
        assert policy_row.component == "LUBRICACIÓN"


def test_group_edit_only_accepts_consumption_policies_for_fleet_families(db):
    body = {
        **group_edit_body(),
        "codes": ["OIL10", "OIL15"],
        "output_quota_policies": [
            {
                "family": "FAMILIA DESCONOCIDA",
                "policy_type": "installed_units",
                "unit": "UND",
                "window_km": 15000,
                "quota_quantity": 3,
            }
        ],
    }
    rejected = request("POST", GROUP_EDIT, json=body)

    assert rejected.status_code == 422, rejected.text
    assert (
        rejected.json()["detail"] == "Uno de los cupos usa una familia que no existe en la flota."
    )
    current = request("GET", GROUP_DETAIL, params={"component": body["current_component"]}).json()
    assert current["group"]["codes"] == body["expected_codes"]
    assert current["output_quota_policies"] == []


def test_individual_frequency_requires_its_observed_version_and_undo_restores_the_value(db):
    factory, _, _ = db
    path = BASE + "/OIL15/correccion"
    body = {
        "component": "ACEITE MOTOR",
        "system": "MOTOR",
        "frequency": {"family": "MISMA FAMILIA", "frequency_km": 16000},
        "recalculate": False,
    }
    created = request("POST", path, json=body)
    assert created.status_code == 200, created.text
    initial = created.json()
    frequency = initial["frequency_overrides"][0]
    body["expected_version"] = initial["item"]["classification_version"]
    body["frequency"].update(frequency_km=18000, expected_version=frequency["version"] + 1)
    stale = request("POST", path, json=body)
    assert stale.status_code == 409, stale.text
    body["frequency"]["expected_version"] = frequency["version"]
    accepted = request("POST", path, json=body)
    assert accepted.status_code == 200, accepted.text
    latest = accepted.json()["frequency_overrides"][0]
    assert latest["id"] == frequency["id"]
    assert latest["frequency_km"] == 18000

    result = request(
        "POST",
        BASE + f"/correcciones/frequency/{frequency['id']}/deshacer",
        json={"expected_version": latest["version"], "reason": "Restaurar", "recalculate": False},
    )

    assert result.status_code == 200, result.text
    current = request("GET", BASE + "/OIL15").json()["frequency_overrides"][0]
    assert current["frequency_km"] == 16000
    assert current["version"] == latest["version"] + 1
    with factory() as session:
        assert "preventive_status" in set(session.scalars(select(RecalculationJob.job_type)))


def test_undo_classification_checks_the_active_record_and_schedules_projection(db):
    factory, _, _ = db
    saved = request(
        "POST",
        BASE + "/OIL15/correccion",
        json={"component": "LUBRICACIÓN", "system": "MOTOR", "recalculate": False},
    )
    assert saved.status_code == 200, saved.text
    detail = saved.json()
    version = detail["item"]["classification_version"]
    classification = detail["classification_id"]
    with factory.begin() as session:
        for job in session.scalars(select(RecalculationJob)):
            job.status = "completed"
    endpoint = BASE + f"/correcciones/classification/{classification}/deshacer"
    revert = {"expected_version": version, "reason": "Restaurar", "recalculate": False}

    result = request("POST", endpoint, json=revert)

    assert result.status_code == 200, result.text
    assert result.json() == {"ok": True}
    fallback = request("GET", BASE + "/OIL15").json()
    assert fallback["item"]["effective_component"] == "ACEITE MOTOR"
    assert fallback["classification_id"] is None
    assert (
        request("POST", endpoint, json={**revert, "expected_version": version + 1}).status_code
        == 404
    )
    assert (
        request(
            "POST", BASE + f"/correcciones/classification/{uuid4()}/deshacer", json=revert
        ).status_code
        == 404
    )
    with factory() as session:
        assert "preventive_status" in set(
            session.scalars(
                select(RecalculationJob.job_type).where(RecalculationJob.status == "pending")
            )
        )


@pytest.mark.parametrize(
    ("edit", "reason"),
    [
        ("individual", ""),
        ("individual", "Revisión técnica acordada"),
        ("grouped", "Validación de taller"),
    ],
)
def test_edit_preserves_own_compatibility_when_assigning_a_variant(db, edit, reason):
    _, url, _ = db
    seed_oils(url, apply=True)
    path = BASE + "/compatibilidades"
    policies = request("GET", path).json()["policies"]
    before = next(p for p in policies if p["code"] == "OIL10")
    variant = request(
        "POST",
        path + "/variantes",
        json={**before, "name": "Variante de taller", "expected_version": None},
    )
    assert variant.status_code == 201, variant.text
    saved_variant = variant.json()
    assignment = {
        "variant_id": saved_variant["id"],
        "variant_expected_version": saved_variant["version"],
        "expected_version": before["version"],
    }
    if edit == "grouped":
        body = group_edit_body()
        body.update(reason=reason, variant_assignments=[{"code": "OIL10", **assignment}])
        result = request("POST", GROUP_EDIT, json=body)
    else:
        result = request(
            "POST",
            BASE + "/OIL10/correccion",
            json={
                "component": "ACEITE MOTOR",
                "system": "MOTOR",
                "reason": reason,
                "recalculate": False,
                "variant_assignment": assignment,
            },
        )

    assert result.status_code == 200, result.text
    after = next(p for p in request("GET", path).json()["policies"] if p["code"] == "OIL10")
    assert after["alternatives"] == before["alternatives"]
    assert after["inherit_variant"] is False
    assert after["variant_id"] == saved_variant["id"]
    assert after["reason"] == (reason or "Asignar variante desde Código ERP")


def test_frequency_undo_skips_inactive_legacy_values_on_reactivation(db):
    factory, _, _ = db
    body = {
        "component": "ACEITE MOTOR",
        "system": "MOTOR",
        "frequency": {"family": "MISMA FAMILIA", "frequency_km": 16000},
        "recalculate": False,
    }
    first = request("POST", BASE + "/OIL15/correccion", json=body)
    assert first.status_code == 200, first.text
    body["expected_version"] = first.json()["item"]["classification_version"]
    with factory.begin() as session:
        legacy = session.scalar(select(ComponentFrequencyOverride))
        legacy.is_active = False

    body["frequency"]["frequency_km"] = 18000
    saved = request("POST", BASE + "/OIL15/correccion", json=body)
    assert saved.status_code == 200, saved.text
    (current,) = saved.json()["frequency_overrides"]
    result = request(
        "POST",
        BASE + f"/correcciones/frequency/{current['id']}/deshacer",
        json={"expected_version": current["version"], "recalculate": False, "reason": "Restaurar"},
    )

    assert result.status_code == 422, result.text
    with factory() as session:
        stored = session.scalar(select(ComponentFrequencyOverride))
        assert stored.is_active is True
        assert stored.frequency_km == 18000
        assert stored.version == current["version"]


def test_catalog_counts_only_vehicles_from_its_plan_families_and_reads_absent_evidence(db):
    factory, _, batch = db
    with factory.begin() as session:
        add_plan_usage(session, batch, 20, "MISMA FAMILIA")
        add_plan_usage(session, batch, 21, "FAMILIA SIN BUSES")

    detail = request("GET", BASE + "/OIL15")

    assert detail.status_code == 200, detail.text
    item = detail.json()["item"]
    assert set(item["families"]) == {"MISMA FAMILIA", "FAMILIA SIN BUSES"}
    assert item["affected_vehicle_count"] == 7
    assert item["frequency_km"] is None
    assert item["erp_description"] is None
    assert item["erp_movement_count"] == 0
    assert item["erp_description_variants"] == 0

    changed = request(
        "POST",
        BASE + "/OIL15/correccion",
        json={
            "component": "ACEITE MOTOR",
            "system": "MOTOR",
            "frequency": {"family": "MISMA FAMILIA", "frequency_km": 16000},
            "recalculate": False,
        },
    )
    assert changed.status_code == 200, changed.text
    saved = changed.json()
    usages = saved["item"]["plan_usages"]
    assert {usage["family"]: usage["frequency_km"] for usage in usages} == {
        "MISMA FAMILIA": 16000,
        "FAMILIA SIN BUSES": None,
    }
    assert {value["family"]: value["frequency_km"] for value in saved["frequency_overrides"]} == {
        "MISMA FAMILIA": 16000
    }

    with factory.begin() as session:
        session.add(
            ImportedSourceRow(
                batch_id=batch,
                source_alias="Salidas",
                source_row_number=35,
                payload={
                    "Codigo Producto": "OIL15",
                    "Descripcion": "ACEITE QA 15W40",
                    "Fecha Movimiento": "2026-01-25T09:00:00",
                },
            )
        )
    item = request("GET", BASE + "/OIL15").json()["item"]
    assert item["erp_description"] == "ACEITE QA 15W40"
    assert item["erp_movement_count"] == item["erp_description_variants"] == 1


def test_group_system_edit_moves_the_existing_compatibility_subject_and_advances_version(db):
    _, url, _ = db
    seed_oils(url, apply=True)
    path = BASE + "/compatibilidades"
    before = next(p for p in request("GET", path).json()["policies"] if p["code"] == "OIL15")
    body = {**group_edit_body(), "system": "SISTEMA QA"}

    result = request("POST", GROUP_EDIT, json=body)

    assert result.status_code == 200, result.text
    current = request(
        "GET", path, params={"component": body["component"], "system": body["system"]}
    )
    assert current.status_code == 200, current.text
    policies = {policy["code"]: policy for policy in current.json()["policies"]}
    assert "OIL15" in policies
    after = policies["OIL15"]
    assert after["subject_id"] == before["subject_id"]
    assert after["system"] == body["system"]
    assert after["subject_version"] == before["subject_version"] + 1
