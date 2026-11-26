from dataclasses import replace
from datetime import date

import pytest
from allin_core import (
    ComponentClassificationOverride,
    ComponentCodeFamilies,
    ComponentFrequencyOverride,
    ComponentOverrideConflict,
    IndependentComponentPolicy,
    IndependentFrequencyRule,
    PlanSequenceOverride,
    apply_component_overrides,
    build_component_catalog,
    build_controlled_component_groups,
    build_family_plan_component_activities,
    build_family_plan_structures,
    infer_independent_policy_from_master,
    infer_plan_component_frequencies,
    normalize_independent_component_policy,
    resolve_independent_component_frequency,
    summarize_erp_descriptions,
)
from allin_core.component_management import apply_code_activity
from allin_core.maintenance_package import PlanSourceRow


def test_independent_policy_resolves_base_and_code_family_exception():
    policy = normalize_independent_component_policy(
        IndependentComponentPolicy(
            component="Alternador",
            default_frequency_km=180000,
            vary_by_code=True,
            vary_by_family=True,
            restrict_codes_by_family=True,
            frequency_rules=(
                IndependentFrequencyRule(code="ALT-B.N", family="FAMILIA B", frequency_km=150000),
            ),
            code_families=(
                ComponentCodeFamilies(code="ALT-A.N", families=("FAMILIA A",)),
                ComponentCodeFamilies(code="ALT-B.N", families=("FAMILIA A", "FAMILIA B")),
            ),
        ),
        codes={"ALT-A.N", "ALT-B.N"},
        families={"FAMILIA A", "FAMILIA B"},
    )
    assert resolve_independent_component_frequency(policy, code="ALT-B.N", family="FAMILIA B") == (
        150000,
        "Control independiente",
    )
    assert resolve_independent_component_frequency(policy, code="ALT-B.N", family="FAMILIA A") == (
        180000,
        "Control independiente",
    )
    assert resolve_independent_component_frequency(policy, code="ALT-A.N", family="FAMILIA B") == (
        None,
        "Código no válido para la familia del vehículo.",
    )


def test_independent_policy_requires_compatibility_for_every_code():
    with pytest.raises(ComponentOverrideConflict, match="todos los códigos"):
        normalize_independent_component_policy(
            IndependentComponentPolicy(
                component="Alternador",
                default_frequency_km=180000,
                restrict_codes_by_family=True,
                code_families=(ComponentCodeFamilies(code="ALT-A.N", families=("FAMILIA A",)),),
            ),
            codes={"ALT-A.N", "ALT-B.N"},
            families={"FAMILIA A"},
        )


def test_independent_code_exception_uses_the_family_gate_without_requiring_a_family_on_rule():
    policy = normalize_independent_component_policy(
        IndependentComponentPolicy(
            component="Alternador",
            default_frequency_km=180000,
            vary_by_code=True,
            restrict_codes_by_family=True,
            frequency_rules=(IndependentFrequencyRule(code="ALT.N", frequency_km=150000),),
            code_families=(ComponentCodeFamilies(code="ALT.N", families=("QA",)),),
        ),
        codes={"ALT.N"},
        families={"QA", "OTRA"},
    )
    assert resolve_independent_component_frequency(policy, code="ALT.N", family="QA")[0] == 150000
    assert resolve_independent_component_frequency(policy, code="ALT.N", family="OTRA")[0] is None


def test_master_seed_requires_an_identified_component():
    assert infer_independent_policy_from_master(" ", ["ALT.N"], {"ALT.N": [150000]}) is None


def test_nonfinite_plan_frequency_is_a_gap_instead_of_a_seed():
    plan = PlanSourceRow(
        2,
        {
            "FAMILIA": "QA",
            "CODIGO_PRODUCTO": "ALT.N",
            "TIPOS_ACTIVIDAD": "CAMBIO",
            "ACTIVO_PLAN": "SI",
            "FRECUENCIA_KM": "Infinity",
        },
    )
    master = PlanSourceRow(
        3,
        {
            "Codigo Producto": "ALT.N",
            "Componente Controlado": "Alternador",
            "Sistema": "Eléctrico",
            "Activo en Ficha": "SI",
        },
    )
    assert infer_plan_component_frequencies([plan], [master]) == ()
    result = build_component_catalog([plan], [master])[0]
    assert result.frequency_km is None
    assert [issue.kind for issue in result.observations] == ["frequency_missing"]


@pytest.mark.parametrize("frequency", [0, float("inf"), float("nan")])
def test_nonpositive_or_nonfinite_current_frequency_is_rejected(frequency):
    with pytest.raises(ComponentOverrideConflict, match="kilómetros mayores que cero"):
        apply_component_overrides(
            [], [], frequencies=[ComponentFrequencyOverride("Alternador", "QA", frequency)]
        )


def test_effective_master_preserves_all_imported_rows_and_orders_new_aliases():
    rows = [
        PlanSourceRow(3, {"Codigo Producto": " ALT.N ", "Activo en Ficha": "NO"}),
        PlanSourceRow(7, {"Codigo Producto": "alt.n", "Activo en Ficha": "SI"}),
    ]
    rule = ComponentClassificationOverride(
        " ALT.N ", "Alternador", "Eléctrico", ("Z.N", " a.n ", "A.N", "ALT.N")
    )
    _, effective = apply_component_overrides([], rows, [rule])
    assert [(row.row_number, row.values["Codigo Producto"]) for row in effective] == [
        (3, " ALT.N "),
        (7, "alt.n"),
        (-1, "A.N"),
        (-2, "Z.N"),
    ]
    assert all(row.values["Componente Controlado"] == "ALTERNADOR" for row in effective)
    assert "Componente Controlado" not in rows[0].values


@pytest.mark.parametrize(
    ("options", "expected"),
    [
        ({"component": " "}, "El control independiente necesita un componente."),
        ({"default_frequency_km": float("inf")}, "La frecuencia base debe ser mayor que cero."),
        (
            {"frequency_rules": (IndependentFrequencyRule(1, "ALT.N", "A"),)},
            "Activa la variación por código antes de agregar esa frecuencia.",
        ),
        (
            {
                "vary_by_code": True,
                "frequency_rules": (IndependentFrequencyRule(1, "", "A"),),
            },
            "Activa la variación por familia antes de agregar esa frecuencia.",
        ),
        (
            {"vary_by_code": True, "frequency_rules": (IndependentFrequencyRule(1),)},
            "La excepción necesita un código.",
        ),
        (
            {"vary_by_family": True, "frequency_rules": (IndependentFrequencyRule(1),)},
            "La excepción necesita una familia.",
        ),
        (
            {
                "vary_by_family": True,
                "frequency_rules": (IndependentFrequencyRule(1, family="Z"),),
            },
            "La familia Z no pertenece a la flota.",
        ),
        (
            {"frequency_rules": (IndependentFrequencyRule(float("nan")),)},
            "Toda excepción debe ser mayor que cero.",
        ),
        (
            {
                "vary_by_code": True,
                "frequency_rules": (
                    IndependentFrequencyRule(1, "alt.n "),
                    IndependentFrequencyRule(2, " ALT.N"),
                ),
            },
            "Cada excepción de frecuencia debe ser única.",
        ),
        (
            {"code_families": (ComponentCodeFamilies("ALT.N", ("Z",)),)},
            "La compatibilidad contiene una familia desconocida.",
        ),
        (
            {
                "restrict_codes_by_family": True,
                "code_families": (ComponentCodeFamilies(" ALT.N ", (" ",)),),
            },
            "Selecciona al menos una familia válida para el código ALT.N.",
        ),
        (
            {
                "restrict_codes_by_family": True,
                "code_families": (ComponentCodeFamilies("ALT.N", ("A",)),),
                "vary_by_code": True,
                "vary_by_family": True,
                "frequency_rules": (IndependentFrequencyRule(1, "ALT.N", "B"),),
            },
            "El código ALT.N no es válido para la familia B.",
        ),
    ],
)
def test_independent_policy_rejects_invalid_dimensions_without_changing_error_precedence(
    options, expected
):
    policy = replace(IndependentComponentPolicy("Alternador", 10_000), **options)
    with pytest.raises(ComponentOverrideConflict) as rejected:
        normalize_independent_component_policy(
            policy, codes=iter(["alt.n", " ALT.N "]), families=iter([" A ", "B", ""])
        )
    assert str(rejected.value) == expected


def test_master_seed_uses_uniform_frequency_as_base():
    policy = infer_independent_policy_from_master(
        "Alternador",
        ("ALT-A.N", "ALT-B.N"),
        {"ALT-A.N": (120000,), "ALT-B.N": (120000,)},
    )

    assert policy is not None
    assert policy.default_frequency_km == 120000
    assert policy.vary_by_code is False
    assert policy.frequency_rules == ()


def test_master_seed_preserves_code_variations_and_uses_shorter_tie():
    policy = infer_independent_policy_from_master(
        "Alternador",
        ("ALT-A.N", "ALT-B.N", "ALT-C.N"),
        {
            "ALT-A.N": (60000,),
            "ALT-B.N": (120000,),
            "ALT-C.N": (180000,),
        },
    )

    assert policy is not None
    assert policy.default_frequency_km == 60000
    assert policy.vary_by_code is True
    assert {(rule.code, rule.frequency_km) for rule in policy.frequency_rules} == {
        ("ALT-B.N", 120000),
        ("ALT-C.N", 180000),
    }


@pytest.mark.parametrize(
    "values",
    [
        {"ALT-A.N": (120000,), "ALT-B.N": ()},
        {"ALT-A.N": (120000,), "ALT-B.N": (None,)},
        {"ALT-A.N": (120000,), "ALT-B.N": (60000, 120000)},
    ],
)
def test_master_seed_rejects_missing_or_conflicting_code_frequency(values):
    assert (
        infer_independent_policy_from_master(
            "Alternador",
            ("ALT-A.N", "ALT-B.N"),
            values,
        )
        is None
    )


def sources():
    plan = [
        PlanSourceRow(
            33,
            {
                "FAMILIA": "VW 17210 CUMMINS BGAS",
                "ACTIVO_PLAN": "SI",
                "CODIGO_PRODUCTO": "0109.0012.N",
                "DESCRIPCION_ERP": "Aceite de transmisión",
                "TIPOS_ACTIVIDAD": "CAMBIO",
                "ACTIVIDADES": "CAMBIAR ACEITE DE CAJA",
                "FRECUENCIA_KM": 40000,
                "MP_APLICA": "MP4",
            },
        ),
        PlanSourceRow(
            34,
            {
                "FAMILIA": "VW 17210 CUMMINS BGAS",
                "ACTIVO_PLAN": "SI",
                "CODIGO_PRODUCTO": "2801.0011.N",
                "DESCRIPCION_ERP": "Aceite SAE 50",
                "TIPOS_ACTIVIDAD": "CAMBIO",
                "ACTIVIDADES": "CAMBIAR ACEITE DE CAJA",
                "FRECUENCIA_KM": 60000,
                "MP_APLICA": "MP4",
            },
        ),
    ]
    master = [
        PlanSourceRow(
            10,
            {
                "Codigo Producto": "0109.0012.N",
                "Descripcion ERP": "Aceite de transmisión",
                "Componente Controlado": "ACEITE CAJA",
                "Sistema": "TRANSMISION",
                "Activo en Ficha": "SI",
            },
        ),
        PlanSourceRow(
            11,
            {
                "Codigo Producto": "2801.0011.N",
                "Descripcion ERP": "Aceite SAE 50",
                "Componente Controlado": "ACEITE MOTOR",
                "Sistema": "SISTEMAS GENERALES",
                "Activo en Ficha": "SI",
            },
        ),
    ]
    return plan, master


@pytest.mark.parametrize(
    "activity",
    [
        "CAMBIAR ACEITE DE CAJA",
        "CAMBIAR FILTRO DE ACEITE",
        "REPARACION COMPLETA DEL MOTOR",
    ],
)
def test_catalog_classification_is_independent_of_mp_activity_and_accepts_correction(activity):
    plan, master = sources()
    plan[1] = PlanSourceRow(
        plan[1].row_number, {**plan[1].values, "ACTIVIDADES": activity, "MP_APLICA": "MP5"}
    )
    before = {item.code: item for item in build_component_catalog(plan, master)}
    assert before["2801.0011.N"].status == "correct"
    assert before["2801.0011.N"].issues == ()
    assert before["2801.0011.N"].observations == ()
    assert before["2801.0011.N"].effective_component == "ACEITE MOTOR"
    assert before["2801.0011.N"].plan_usages[0].activity == activity
    assert before["2801.0011.N"].plan_usages[0].maintenance_types == ("MP5",)

    correction = ComponentClassificationOverride(
        code="2801.0011.n",
        component="Aceite caja",
        system="Transmision",
        equivalent_codes=("0109.0012.n",),
        version=2,
    )
    after = {item.code: item for item in build_component_catalog(plan, master, [correction])}
    assert after["2801.0011.N"].effective_component == "ACEITE CAJA"
    assert after["2801.0011.N"].status == "corrected"
    assert after["2801.0011.N"].classification_version == 2


def test_observed_output_codes_are_deduplicated_and_unclassified_without_touching_sources():
    plan, master = sources()
    before = {item.code: item for item in build_component_catalog(plan, master)}
    observed = [" 2801.0011.n ", " NEW.N ", "new.n", "NEW.R", "", "   ", None, 42.0]
    expanded = {
        item.code: item for item in build_component_catalog(plan, master, observed_codes=observed)
    }
    assert set(expanded) == set(before) | {"NEW.N", "NEW.R", "42"}
    for code, item in before.items():
        assert expanded[code] == item
    for code in ("NEW.N", "NEW.R", "42"):
        item = expanded[code]
        assert item.status == "unclassified"
        assert item.effective_component == item.effective_system == ""
        assert not item.plan_usages and item.frequency_km is None
        assert item.classification_version is None
    assert {item.code: item for item in build_component_catalog(plan, master)} == before
    corrected = {
        item.code: item
        for item in build_component_catalog(
            plan,
            master,
            [
                ComponentClassificationOverride(
                    code="new.n", component="PUERTA", system="CARROCERIA", version=3
                ),
            ],
            observed_codes=observed,
        )
    }
    assert corrected["NEW.N"].effective_component == "PUERTA"
    assert corrected["NEW.N"].classification_version == 3
    assert corrected["NEW.R"].status == "unclassified"


@pytest.mark.parametrize("label", ["PENDIENTE DE CLASIFICAR", " pendiente   de clasificar "])
def test_placeholder_is_unclassified_but_preserves_imported_label_and_explicit_corrections(label):
    plan = [
        PlanSourceRow(
            12,
            {
                "CODIGO_PRODUCTO": "HOLD.N",
                "FAMILIA": "QA",
                "TIPOS_ACTIVIDAD": "CAMBIO",
                "FRECUENCIA_KM": 15000,
            },
        )
    ]
    master = [
        PlanSourceRow(
            2,
            {
                "Codigo Producto": "HOLD.N",
                "Componente Controlado": label,
                "Sistema": "SISTEMA POR DEFINIR",
                "Activo en Ficha": "SI",
            },
        )
    ]
    item = build_component_catalog([], master)[0]
    assert item.status == "unclassified"
    assert item.effective_component == item.effective_system == ""
    assert item.imported_component == label.strip().upper()
    assert not build_controlled_component_groups([item])
    assert master[0].values["Componente Controlado"] == label
    assert infer_plan_component_frequencies(plan, master) == ()
    correction = ComponentClassificationOverride(
        code="HOLD.N", component="FILTRO ACEITE", system="MOTOR", version=3
    )
    corrected = build_component_catalog([], master, [correction])[0]
    assert corrected.effective_component == "FILTRO ACEITE"
    assert corrected.status == "corrected"
    assert corrected.imported_component == item.imported_component
    assert infer_plan_component_frequencies(plan, master, [correction]) == (
        ComponentFrequencyOverride("FILTRO ACEITE", "QA", 15000),
    )


def test_family_frequency_overrides_effective_plan_without_mutating_imports():
    plan, master = sources()
    effective_plan, effective_master = apply_component_overrides(
        plan,
        master,
        [
            ComponentClassificationOverride(
                code="2801.0011.N",
                component="ACEITE CAJA",
                system="TRANSMISION",
                equivalent_codes=("0109.0012.N",),
            )
        ],
        [
            ComponentFrequencyOverride(
                component="ACEITE CAJA",
                family="VW 17210 CUMMINS BGAS",
                frequency_km=45000,
            )
        ],
    )
    assert {row.values["FRECUENCIA_KM"] for row in effective_plan} == {45000.0}
    corrected = next(
        row for row in effective_master if row.values["Codigo Producto"] == "2801.0011.N"
    )
    assert corrected.values["Componente Controlado"] == "ACEITE CAJA"
    assert master[1].values["Componente Controlado"] == "ACEITE MOTOR"
    assert plan[0].values["FRECUENCIA_KM"] == 40000


def test_initial_plan_frequency_is_inferred_only_when_source_is_unambiguous():
    plan, master = sources()
    inferred = infer_plan_component_frequencies(plan, master)

    assert {(value.component, value.frequency_km) for value in inferred} == {
        ("ACEITE CAJA", 40000.0),
        ("ACEITE MOTOR", 60000.0),
    }

    conflicting = [
        *plan,
        PlanSourceRow(99, {**plan[0].values, "FRECUENCIA_KM": 45000}),
    ]
    assert {
        (value.component, value.frequency_km)
        for value in infer_plan_component_frequencies(conflicting, master)
    } == {("ACEITE MOTOR", 60000.0)}


def test_plan_frequency_seed_excludes_inactive_inspection_and_unscoped_rows():
    plan, master = sources()
    base = plan[0].values
    extra = [
        PlanSourceRow(40, base | {"ACTIVO_PLAN": "NO", "FRECUENCIA_KM": 50000}),
        PlanSourceRow(41, base | {"TIPOS_ACTIVIDAD": "INSPECCION", "FRECUENCIA_KM": 50000}),
        PlanSourceRow(42, base | {"FAMILIA": ""}),
        PlanSourceRow(43, base | {"CODIGO_PRODUCTO": "SIN.CLASIF.N"}),
        PlanSourceRow(44, base | {"CODIGO_PRODUCTO": "", "FRECUENCIA_KM": 12345}),
    ]
    master.append(PlanSourceRow(45, master[0].values | {"Codigo Producto": ""}))
    result = infer_plan_component_frequencies([*plan, *extra], master)
    assert [(item.family, item.component, item.frequency_km) for item in result] == [
        ("VW 17210 CUMMINS BGAS", "ACEITE CAJA", 40000),
        ("VW 17210 CUMMINS BGAS", "ACEITE MOTOR", 60000),
    ]


def test_calculation_can_require_the_single_current_frequency():
    plan, master = sources()
    effective, _ = apply_component_overrides(
        plan,
        master,
        require_current_frequencies=True,
    )
    assert {row.values["FRECUENCIA_KM"] for row in effective} == {None}


def test_overlapping_equivalence_groups_are_rejected():
    plan, master = sources()
    with pytest.raises(ComponentOverrideConflict, match="incompatibles"):
        apply_component_overrides(
            plan,
            master,
            [
                ComponentClassificationOverride(
                    code="A.N",
                    component="FILTRO",
                    system="MOTOR",
                    equivalent_codes=("SHARED.N",),
                ),
                ComponentClassificationOverride(
                    code="B.N",
                    component="ACEITE",
                    system="MOTOR",
                    equivalent_codes=("SHARED.N",),
                ),
            ],
        )


def test_erp_descriptions_are_grouped_as_evidence_without_classifying():
    descriptions = summarize_erp_descriptions(
        [
            PlanSourceRow(
                2,
                {
                    "Codigo Producto": "2801.0011.N",
                    "Descripcion": "Aceite de transmisión",
                    "Fecha Movimiento": "2026-08-20T00:00:00",
                },
            ),
            PlanSourceRow(
                3,
                {
                    "Codigo Producto": "2801.0011.n",
                    "Descripcion": " ACEITE DE TRANSMISIÓN ",
                    "Fecha Movimiento": "2026-08-28T00:00:00",
                },
            ),
            PlanSourceRow(
                4,
                {
                    "Codigo Producto": "2801.0011.N",
                    "Descripcion": "ACEITE\u00a0DE\u00a0TRANSMISIÓN",
                    "Fecha Movimiento": "2026-08-27T00:00:00",
                },
            ),
            PlanSourceRow(
                5,
                {
                    "Codigo Producto": "OTRO.N",
                    "Descripcion": "No corresponde",
                    "Fecha Movimiento": "2026-08-29T00:00:00",
                },
            ),
        ],
        "2801.0011.N",
    )

    assert len(descriptions) == 1
    assert descriptions[0].description == "Aceite de transmisión"
    assert descriptions[0].movement_count == 3
    assert descriptions[0].last_movement_date.isoformat() == "2026-08-28"


def test_description_evidence_orders_by_count_recency_and_label():
    observations = [
        ("Sin fecha", None),
        ("Última", "2026-08-28"),
        ("Más frecuente", "2026-08-20"),
        ("MÁS FRECUENTE", "2026-08-20"),
        ("Z primera fecha", "0001-01-01"),
        ("Anterior", "2026-08-10"),
        ("A sin fecha", None),
    ]
    moves = [
        PlanSourceRow(i, {"Codigo Producto": "F.N", "Descripcion": name, "Fecha Movimiento": day})
        for i, (name, day) in enumerate(observations, start=1)
    ]
    descriptions = summarize_erp_descriptions(moves, "F.N")
    assert [(item.description, item.movement_count) for item in descriptions] == [
        ("Más frecuente", 2),
        ("Última", 1),
        ("Anterior", 1),
        ("Z primera fecha", 1),
        ("A sin fecha", 1),
        ("Sin fecha", 1),
    ]
    assert descriptions[3].last_movement_date == date.min
    assert descriptions[4].last_movement_date is None


def test_catalog_can_be_grouped_by_controlled_component():
    plan, master = sources()
    groups = build_controlled_component_groups(build_component_catalog(plan, master))

    aceite_motor = next(group for group in groups if group.component == "ACEITE MOTOR")
    assert aceite_motor.system == "SISTEMAS GENERALES"
    assert aceite_motor.codes == ("2801.0011.N",)
    assert aceite_motor.families == ("VW 17210 CUMMINS BGAS",)
    assert aceite_motor.issues == ()


def test_catalog_keeps_exact_code_activity_and_uses_plan_name_when_master_name_is_blank():
    plan, master = sources()
    master = [
        replace(
            master[0], values=master[0].values | {"Descripcion ERP": "", "Activo en Ficha": "NO"}
        ),
        master[1],
    ]
    plan.extend(
        [
            PlanSourceRow(70, plan[0].values | {"CODIGO_PRODUCTO": "COTIZAR"}),
            PlanSourceRow(71, plan[0].values | {"CODIGO_PRODUCTO": ""}),
        ]
    )
    items = build_component_catalog(plan, master)
    assert [item.code for item in items] == ["0109.0012.N", "2801.0011.N"]
    first, other = items
    assert first.erp_name == "Aceite de transmisión"
    assert first.imported_component == "ACEITE CAJA"
    assert other.erp_name == master[1].values["Descripcion ERP"]

    active = apply_code_activity(items, {first.code: (False, 7)})
    assert (active[0].is_active, active[0].activity_version) == (False, 7)
    assert active[1] == other
    assert (first.is_active, first.activity_version) == (True, None)


def test_family_plan_groups_codes_and_keeps_mp_membership():
    plan, master = sources()
    master.append(
        PlanSourceRow(
            12,
            {
                "Codigo Producto": "0109.0013.N",
                "Componente Controlado": "ACEITE CAJA",
                "Sistema": "TRANSMISION",
                "Activo en Ficha": "SI",
            },
        )
    )
    plan[0].values.update({"CANTIDAD": 1, "CANTIDAD_POR_MP": "MP4: 2,5", "UNIDAD": "L"})
    activities = build_family_plan_component_activities(build_component_catalog(plan, master))

    aceite_caja = next(value for value in activities if value.component == "ACEITE CAJA")
    assert aceite_caja.family == "VW 17210 CUMMINS BGAS"
    assert aceite_caja.maintenance_types == ("MP4",)
    assert aceite_caja.codes == ("0109.0012.N",)
    assert aceite_caja.frequency_km == 40000
    assert aceite_caja.frequency_role == "unresolved"
    assert aceite_caja.activity_role == "change"
    assert aceite_caja.conflicting is False
    assert aceite_caja.parts[0]["description"] == "Aceite de transmisión"
    assert aceite_caja.parts[0]["quantity_by_mp"] == {"MP4": 2.5}
    assert aceite_caja.parts[0]["unit"] == "L"
    assert aceite_caja.parts[0]["associated_codes"] == ("0109.0013.N",)


def test_family_plan_classifies_reviews_and_keeps_mixed_activities_as_changes():
    plan, master = sources()
    plan.extend(
        [
            PlanSourceRow(
                35,
                {
                    "FAMILIA": "VW 17210 CUMMINS BGAS",
                    "ACTIVO_PLAN": "SI",
                    "CODIGO_PRODUCTO": "2202.0005.N",
                    "DESCRIPCION_ERP": "Soporte de motor",
                    "TIPOS_ACTIVIDAD": "INSPECCION",
                    "ACTIVIDADES": "REVISAR SOPORTES DE MOTOR",
                    "FRECUENCIA_KM": 60000,
                    "MP_APLICA": "MP4",
                },
            ),
            PlanSourceRow(
                36,
                {
                    "FAMILIA": "VW 17210 CUMMINS BGAS",
                    "ACTIVO_PLAN": "SI",
                    "CODIGO_PRODUCTO": "0204.5605.N",
                    "DESCRIPCION_ERP": "Turbo",
                    "TIPOS_ACTIVIDAD": "INSPECCION | CAMBIO",
                    "ACTIVIDADES": "REVISAR TURBO Y CAMBIAR SI CORRESPONDE",
                    "FRECUENCIA_KM": 60000,
                    "MP_APLICA": "MP4",
                },
            ),
            PlanSourceRow(
                37,
                {
                    "FAMILIA": "VW 17210 CUMMINS BGAS",
                    "ACTIVO_PLAN": "SI",
                    "CODIGO_PRODUCTO": "9900.0001.N",
                    "DESCRIPCION_ERP": "Grasa multipropósito",
                    "TIPOS_ACTIVIDAD": "ENGRASE",
                    "ACTIVIDADES": "ENGRASAR CRUCETAS",
                    "FRECUENCIA_KM": 15000,
                    "MP_APLICA": "MP4",
                },
            ),
        ]
    )
    master.extend(
        [
            PlanSourceRow(
                12,
                {
                    "Codigo Producto": "2202.0005.N",
                    "Descripcion ERP": "Soporte de motor",
                    "Componente Controlado": "SOPORTE MOTOR",
                    "Sistema": "MOTOR",
                    "Activo en Ficha": "SI",
                },
            ),
            PlanSourceRow(
                13,
                {
                    "Codigo Producto": "0204.5605.N",
                    "Descripcion ERP": "Turbo",
                    "Componente Controlado": "TURBO",
                    "Sistema": "SISTEMAS GENERALES",
                    "Activo en Ficha": "SI",
                },
            ),
            PlanSourceRow(
                14,
                {
                    "Codigo Producto": "9900.0001.N",
                    "Descripcion ERP": "Grasa multipropósito",
                    "Componente Controlado": "CRUCETAS",
                    "Sistema": "TRANSMISION",
                    "Activo en Ficha": "SI",
                },
            ),
        ]
    )

    activities = build_family_plan_component_activities(build_component_catalog(plan, master))
    by_component = {activity.component: activity for activity in activities}

    assert [activity.activity_role for activity in activities] == [
        "change",
        "change",
        "change",
        "review",
        "other",
    ]
    assert by_component["SOPORTE MOTOR"].activity_role == "review"
    assert by_component["TURBO"].activity_role == "change"
    assert by_component["TURBO"].activity_types == ("CAMBIO", "INSPECCION")
    assert by_component["CRUCETAS"].activity_role == "other"


def test_family_plan_activities_require_both_scope_fields_and_filter_zero_step_intervals():
    plan, master = sources()
    first, second = plan
    plan = [
        replace(first, values=first.values | {"FRECUENCIA_KM": 0.005}),
        replace(second, values=second.values | {"FRECUENCIA_KM": 0.5}),
        PlanSourceRow(90, first.values | {"FAMILIA": ""}),
        PlanSourceRow(91, first.values | {"ACTIVIDADES": ""}),
    ]
    activities = build_family_plan_component_activities(
        build_component_catalog(plan, master),
        {" vw 17210 cummins bgas ": (0, 0.5)},
    )
    assert [(row.component, row.frequency_role, row.source_rows) for row in activities] == [
        ("ACEITE CAJA", "component_interval", (33,)),
        ("ACEITE MOTOR", "sequence_interval", (34,)),
    ]


def test_family_plan_orders_the_selected_cycle_and_disconnected_steps_numerically():
    family = "FAMILIA 71"
    sequence = [
        PlanSourceRow(
            i,
            {
                "FAMILIA": family,
                "MP_ACTUAL": current,
                "MP_SIGUIENTE_BASE": following,
                "INTERVALO_KM": 1000,
            },
        )
        for i, (current, following) in enumerate(
            [("MP12", "MP12"), ("MP8", "MP8"), ("MP2", "MP7"), ("MP7", "MP2")]
        )
    ]
    specials = [
        PlanSourceRow(i, {"FAMILIA": family, "MP_BASE": "MP7", "MP_ESPECIAL": code})
        for i, code in enumerate(["MP10", "MP5"])
    ]
    (structure,) = build_family_plan_structures(sequence, specials)
    assert [step.current_maintenance for step in structure.sequence_steps] == [
        "MP2",
        "MP7",
        "MP8",
        "MP12",
    ]
    assert [row.special_maintenance for row in structure.special_maintenances] == ["MP5", "MP10"]


@pytest.mark.parametrize("component, family", [("", "QA"), ("ACEITE CAJA", "")])
def test_frequency_override_requires_both_dimensions(component, family):
    with pytest.raises(ComponentOverrideConflict, match="componente, familia y kilómetros"):
        apply_component_overrides(
            [], [], frequencies=[ComponentFrequencyOverride(component, family, 30000)]
        )


def test_duplicate_frequency_overrides_agree_or_report_a_conflict():
    plan, master = sources()
    first = ComponentFrequencyOverride("ACEITE CAJA", "VW 17210 CUMMINS BGAS", 30000)
    same = replace(first, component=" aceite caja ", version=3)
    effective, _ = apply_component_overrides(plan, master, frequencies=[first, same])
    assert effective[0].values["FRECUENCIA_KM"] == 30000

    with pytest.raises(ComponentOverrideConflict, match="dos frecuencias"):
        apply_component_overrides(
            plan, master, frequencies=[first, replace(same, frequency_km=60000)]
        )


def test_classification_corrections_require_a_reference_code():
    with pytest.raises(ComponentOverrideConflict, match="necesita un componente"):
        apply_component_overrides([], [], [ComponentClassificationOverride("", "FILTRO", "")])


def test_family_plan_separates_sequence_from_specials_and_component_intervals():
    structures = build_family_plan_structures(
        [
            PlanSourceRow(
                row,
                {
                    "FAMILIA": "FAMILIA A",
                    "MP_ACTUAL": current,
                    "MP_SIGUIENTE_BASE": following,
                    "INTERVALO_KM": 15000,
                    "ACTIVO": "SI",
                },
            )
            for row, (current, following) in enumerate(
                [("MP1", "MP2"), ("MP2", "MP3"), ("MP3", "MP4"), ("MP4", "MP1")],
                start=2,
            )
        ],
        [
            PlanSourceRow(
                2,
                {
                    "FAMILIA": "FAMILIA A",
                    "MP_BASE": "MP4",
                    "MP_ESPECIAL": "MP5",
                    "KM_HITO_ESPECIAL": 120000,
                    "MULTIPLO_REPETICION_KM": 240000,
                    "TOLERANCIA_KM": 7500,
                    "ACTIVO": "SI",
                },
            )
        ],
    )

    assert [
        (step.current_maintenance, step.next_maintenance, step.interval_km)
        for step in structures[0].sequence_steps
    ] == [
        ("MP1", "MP2", 15000.0),
        ("MP2", "MP3", 15000.0),
        ("MP3", "MP4", 15000.0),
        ("MP4", "MP1", 15000.0),
    ]
    assert structures[0].special_maintenances[0].special_maintenance == "MP5"

    effective = build_family_plan_structures(
        [
            PlanSourceRow(
                2,
                {
                    "FAMILIA": "FAMILIA A",
                    "MP_ACTUAL": "MP1",
                    "MP_SIGUIENTE_BASE": "MP2",
                    "INTERVALO_KM": 15000,
                    "ACTIVO": "SI",
                },
            )
        ],
        [],
        [PlanSequenceOverride("FAMILIA A", "MP1", "MP2", 18000, version=3)],
    )
    assert effective[0].sequence_steps[0].interval_km == 18000
    assert effective[0].sequence_steps[0].imported_interval_km == 15000
    assert effective[0].sequence_steps[0].override_version == 3

    plan, master = sources()
    activities = build_family_plan_component_activities(
        build_component_catalog(plan, master),
        {"VW 17210 CUMMINS BGAS": (15000.0,)},
    )
    assert {item.frequency_role for item in activities} == {"component_interval"}


def test_explicit_empty_override_leaves_imported_code_unclassified():
    plan, master = sources()
    catalog = build_component_catalog(
        plan,
        master,
        [
            ComponentClassificationOverride(
                code="2801.0011.N",
                component="",
                system="",
                version=3,
            )
        ],
    )

    item = next(value for value in catalog if value.code == "2801.0011.N")
    assert item.imported_component == "ACEITE MOTOR"
    assert item.effective_component == ""
    assert item.status == "unclassified"
    assert item.classification_version == 3


def test_classification_without_system_preserves_imports_and_equivalences():
    plan, master = sources()
    correction = ComponentClassificationOverride(
        code="2801.0011.N", component="GRASA", system="", equivalent_codes=("NEW.N",), version=4
    )
    before = [dict(row.values) for row in master]
    result = {
        item.code: item
        for item in build_component_catalog(plan, master, [correction], observed_codes=["NEW.N"])
    }
    for code in ("2801.0011.N", "NEW.N"):
        assert result[code].effective_component == "GRASA"
        assert result[code].effective_system == ""
        assert result[code].status == "corrected"
        assert result[code].classification_version == 4
    assert [row.values for row in master] == before


@pytest.mark.parametrize(
    "systems, supplied, expected",
    [
        ([], "", ""),
        (["MOTOR"], "", "MOTOR"),
        (["MOTOR", "CAJA"], "CAJA", "CAJA"),
        ([], "NUEVO SISTEMA", "NUEVO SISTEMA"),
    ],
)
def test_classification_resolves_system_only_from_explicit_associations(
    systems, supplied, expected
):
    from allin_core.component_management import resolve_classification_system

    master = [
        PlanSourceRow(
            index + 1,
            {
                "Codigo Producto": f"QA-{index}",
                "Componente Controlado": "GRASA",
                "Sistema": system,
                "Activo en Ficha": "SI",
            },
        )
        for index, system in enumerate(systems)
    ]
    items = build_component_catalog([], master)
    assert resolve_classification_system(" grasa ", supplied, items) == expected


def test_classification_requires_a_choice_when_multiple_systems_exist():
    from allin_core.component_management import resolve_classification_system

    master = [
        PlanSourceRow(
            index + 1,
            {
                "Codigo Producto": f"QA-{index}",
                "Componente Controlado": "GRASA",
                "Sistema": system,
                "Activo en Ficha": "SI",
            },
        )
        for index, system in enumerate(["MOTOR", "CAJA"])
    ]
    with pytest.raises(ComponentOverrideConflict, match="varios sistemas"):
        resolve_classification_system("GRASA", "", build_component_catalog([], master))
    with pytest.raises(ComponentOverrideConflict, match="componente controlado"):
        resolve_classification_system("", "MOTOR", [])


def test_catalog_observations_keep_typed_plan_context_after_a_classification_correction():
    from allin_core.component_management import has_catalog_observations

    plan, master = sources()
    plan = [
        PlanSourceRow(
            index,
            {
                **plan[1].values,
                "FAMILIA": family,
                "ACTIVIDADES": activity,
                "FRECUENCIA_KM": frequency,
            },
        )
        for index, family, activity, frequency in [
            (101, "FAMILIA A", "CAMBIAR ACEITE DE MOTOR", 10000),
            (102, "FAMILIA A", "CAMBIAR ACEITE DE MOTOR", 20000),
            (103, "FAMILIA B", "CAMBIAR ACEITE DE MOTOR", None),
        ]
    ]
    correction = ComponentClassificationOverride(
        code="2801.0011.N", component="ACEITE MOTOR", system="MOTOR", version=3
    )
    items = {
        item.code: item
        for item in build_component_catalog(
            plan, master, [correction], observed_codes=["UNKNOWN.N"]
        )
    }
    item = items["2801.0011.N"]
    assert item.status == "corrected" and has_catalog_observations(item)
    assert [
        (value.kind, value.family, value.activity, value.source_row) for value in item.observations
    ] == [
        ("frequency_conflict", "FAMILIA A", "", None),
        ("frequency_missing", "FAMILIA B", "CAMBIAR ACEITE DE MOTOR", 103),
    ]
    assert len(item.issues) == 2
    assert not has_catalog_observations(items["UNKNOWN.N"])
    assert items["UNKNOWN.N"].observations[0].kind == "unclassified"
    assert not has_catalog_observations(items["0109.0012.N"])


def test_catalog_preserves_real_master_conflicts_independently_of_mp_activities():
    plan, master = sources()
    initial = {item.code: item for item in build_component_catalog(plan, master)}
    assert initial["2801.0011.N"].observations == ()
    master.append(PlanSourceRow(99, {**master[1].values, "Componente Controlado": "ACEITE CAJA"}))
    conflicted = {item.code: item for item in build_component_catalog(plan, master)}
    assert conflicted["2801.0011.N"].observations[0].kind == "classification_conflict"
