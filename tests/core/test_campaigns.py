from copy import deepcopy

from allin_core.campaigns import campaign_bus_coverage


def test_coverage_is_exact_active_and_never_assumes_quantity_completion():
    item = {"component": "ACEITE", "system": "MOTOR", "condition": "new", "quantity": 6}
    items = [item, {**item, "system": ""}, {**item, "condition": "repair"}]
    records = [
        {**item, "id": "1", "performed_on": "2026-10-01", "is_active": True, "quantity": 1},
        {**item, "id": "2", "performed_on": "2026-10-02", "is_active": True, "quantity": 2},
        {**item, "id": "3", "performed_on": "2026-10-03", "is_active": False},
        {**item, "id": "4", "performed_on": "2026-10-04", "is_active": True, "system": "OTRO"},
    ]
    before = deepcopy((items, records))
    result = campaign_bus_coverage(items, records)
    assert result["component_total"] == 3
    assert result["components_with_record"] == 1
    assert result["components_without_record"] == 2
    assert result["active_records"] == 3
    assert result["coverage"][0]["record"]["id"] == "2"
    assert result["coverage"][0]["record"]["quantity"] == 2
    assert result["coverage"][1]["record"] is None
    assert result["coverage"][2]["record"] is None
    assert (items, records) == before
    # Removing/adding a template item never reassigns a historical work record.
    assert (
        campaign_bus_coverage([dict(item, component="FILTRO")], records)["components_with_record"]
        == 0
    )


def test_coverage_reproducible_ties_and_all_annulled_or_empty():
    item = {"component": "FILTRO", "system": "", "condition": "repair"}
    a = dict(item, id="a", performed_on="2026-10-01", is_active=True, updated_at="2026-10-02")
    b = dict(a, id="b")
    for records in ([a, b], [b, a]):
        assert campaign_bus_coverage([item], records)["coverage"][0]["record"]["id"] == "b"
    retired = campaign_bus_coverage([item], [dict(a, is_active=False)])
    assert retired["active_records"] == 0
    assert retired["components_without_record"] == 1
    assert retired["last_performed_on"] == "2026-10-01"
    assert campaign_bus_coverage([item], [])["last_performed_on"] is None
