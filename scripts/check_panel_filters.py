"""Live read-only parity of grouped filters versus the existing exact state filter."""

import json

import httpx


def main():
    with httpx.Client(base_url="http://127.0.0.1:8002", timeout=15) as client:

        def fetch(params=()):
            response = client.get("/preventivos/panel", params=[*params, ("limit", "100")])
            response.raise_for_status()
            data = response.json()
            rows = list(data["items"])
            for offset in range(100, data["total"], 100):
                page = client.get(
                    "/preventivos/panel",
                    params=[*params, ("limit", "100"), ("offset", str(offset))],
                )
                page.raise_for_status()
                assert page.json()["calculation_id"] == data["calculation_id"]
                rows.extend(page.json()["items"])
            assert len(rows) == data["total"]
            return data, rows

        baseline, all_rows = fetch()
        # Independent expected unions of legacy exact labels, not core implementation calls.
        groups = {
            "vencido": [
                s for s in baseline["states"] if s.startswith(("Vencido MP", "Corresponde MP"))
            ],
            "proximo": [
                s for s in baseline["states"] if s.startswith(("Proximo MP", "Próximo MP"))
            ],
            "al_dia": [s for s in baseline["states"] if s in {"Al dia", "Al día"}],
            "sin_plan": [s for s in baseline["states"] if s == "Sin plan de mantenimiento"],
            "revisar": [s for s in baseline["states"] if s == "Revisar"],
            "sin_registro": [s for s in baseline["states"] if s == "Sin registro"],
        }
        comparisons = 0
        for group, labels in groups.items():
            actual, items = fetch([("states", group)])
            expected = []
            for label in labels:
                expected.extend(fetch([("state", label)])[1])
            assert sorted(items, key=lambda r: r["padron"]) == sorted(
                expected, key=lambda r: r["padron"]
            )
            assert actual["state_options"] == baseline["state_options"]
            assert actual["next_mps"] == baseline["next_mps"]
            comparisons += 1
        for mps in ([mp] for mp in baseline["next_mps"]):
            params = [("next_mp", mp) for mp in mps]
            actual, items = fetch(params)
            assert items == [r for r in all_rows if r["next_maintenance_type"] in mps]
            comparisons += 1
        selected_mps = baseline["next_mps"][:2]
        labels = groups["vencido"] + groups["proximo"]
        params = [("states", "vencido"), ("states", "proximo")]
        params += [("next_mp", mp) for mp in selected_mps]
        actual, items = fetch(params)
        expected = [
            r
            for r in all_rows
            if r["preventive_state"] in labels
            and (not selected_mps or r["next_maintenance_type"] in selected_mps)
        ]
        assert items == expected
        assert actual["calculation_id"] == baseline["calculation_id"]
        assert actual["fleet_total"] == baseline["fleet_total"]
        assert actual["alert_total"] == baseline["alert_total"]
        descending, descending_items = fetch([("sort", "padron_desc")])
        assert descending_items == list(reversed(all_rows))
        assert descending["sort_options"] == baseline["sort_options"]
        comparisons += 1

        def remaining_key(row):
            value = row["remaining_km"]
            return (value is None, value if value is not None else 0, row["padron"])

        _, remaining_items = fetch([("sort", "remaining_asc")])
        assert remaining_items == sorted(all_rows, key=remaining_key)
        comparisons += 1

        def priority(row):
            state = row["preventive_state"] or ""
            if state.startswith(("Vencido MP", "Corresponde MP")):
                return 1
            if state.startswith(("Proximo MP", "Próximo MP")):
                return 2
            return {
                "Revisar": 3,
                "Sin registro": 4,
                "Sin plan de mantenimiento": 5,
                "Al dia": 6,
                "Al día": 6,
            }.get(state, 7)

        _, priority_items = fetch([("sort", "priority")])
        assert priority_items == sorted(
            all_rows,
            key=lambda row: (priority(row), *remaining_key(row)),
        )
        comparisons += 1
        print(
            json.dumps(
                {
                    "calculation_id": baseline["calculation_id"],
                    "vehicles": len(all_rows),
                    "comparisons": comparisons + 1,
                    "differences": 0,
                    "state_options": [o["label"] for o in baseline["state_options"]],
                    "next_mps": baseline["next_mps"],
                    "sort_options": [o["label"] for o in baseline["sort_options"]],
                },
                indent=2,
            )
        )


if __name__ == "__main__":
    main()
