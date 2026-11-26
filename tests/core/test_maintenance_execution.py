import pytest
from allin_core import InvalidMaintenanceChecklist, validate_maintenance_checklist


def test_execution_checklist_requires_every_unique_plan_row_and_notes_exceptions():
    validate_maintenance_checklist([10, 11], [(10, True, None), (11, False, "No llegó")])

    with pytest.raises(InvalidMaintenanceChecklist, match="cambió"):
        validate_maintenance_checklist([10, 11], [(10, True, None)])
    with pytest.raises(InvalidMaintenanceChecklist, match="cambió"):
        validate_maintenance_checklist([10, 11], [(10, True, None), (12, True, None)])
    with pytest.raises(InvalidMaintenanceChecklist, match="repetidos"):
        validate_maintenance_checklist([10, 11], [(10, True, None), (10, True, None)])
    with pytest.raises(InvalidMaintenanceChecklist, match="observación"):
        validate_maintenance_checklist([10], [(10, False, " ")])
