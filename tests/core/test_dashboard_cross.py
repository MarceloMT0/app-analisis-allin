from allin_core.dashboard_cross import (
    compare_life_with_reference,
    component_needs_by_family,
    fleet_maintenance_counts,
)


def test_fleet_counts_distinguish_each_source_and_require_both_overdue_flags():
    preventive = [
        {"padron": padron, "overdue": overdue}
        for padron, overdue in [("500", True), ("501", True), ("502", False), ("503", False)]
    ]
    parts = [
        {"padron": "500", "overdue": True},
        {"padron": "500", "overdue": False},
        {"padron": "501"},
        {"padron": "502", "overdue": True},
        {"padron": "LOST", "overdue": True},
    ]
    needs = [{"padron": "501"}, {"padron": "501"}, {"padron": "LOST"}]
    cases = [{"padron": "502"}, {"padron": "LOST"}]

    assert fleet_maintenance_counts(preventive, parts, needs, cases) == [
        dict(preventive[0], overdue_parts=1, needs=0, cases=0, both_overdue=True),
        dict(preventive[1], overdue_parts=0, needs=2, cases=0, both_overdue=False),
        dict(preventive[2], overdue_parts=1, needs=0, cases=1, both_overdue=False),
        dict(preventive[3], overdue_parts=0, needs=0, cases=0, both_overdue=False),
    ]


def test_needs_and_overdue_parts_share_only_the_exact_family_and_component_scope():
    scope = {"family": "A", "component": "FILTRO", "system": "MOTOR"}
    brakes = dict(scope, system="FRENOS")
    other = dict(scope, family="B")
    parts = [dict(scope, overdue=True), dict(scope, overdue=False), dict(brakes, overdue=True)]

    assert component_needs_by_family(parts, [scope, scope, other]) == [
        dict(scope, overdue_parts=1, needs=2),
        dict(brakes, overdue_parts=1, needs=0),
        dict(other, overdue_parts=0, needs=1),
    ]


def test_life_difference_requires_a_single_reference_for_the_same_vehicle_and_system():
    scope = {"padron": "500", "component": "FILTRO", "system": "MOTOR"}
    brakes = dict(scope, system="FRENOS")
    other = dict(scope, padron="501")
    parts = [
        dict(scope, frequency=50),
        dict(scope, frequency=50),
        dict(brakes, frequency=20),
        dict(brakes, frequency=25),
    ]
    history = [
        dict(scope, distance=0),
        dict(scope, distance=None),
        dict(brakes, distance=10),
        dict(other, distance=40),
    ]

    assert compare_life_with_reference(history, parts) == [
        dict(history[0], frequency=50, difference=-50),
        dict(history[1], frequency=50, difference=None),
        dict(history[2], frequency=None, difference=None),
        dict(history[3], frequency=None, difference=None),
    ]
