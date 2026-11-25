import json
from pathlib import Path

import httpx


def test_check_panel_filters_freezes_the_publication_across_pages(monkeypatch, capsys):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    import check_panel_filters

    profiles = (
        ("Vencido MP1", "MP1", -25),
        ("Próximo MP2", "MP2", 36),
        ("Corresponde MP3", "MP3", 0),
        (None, "MP1", None),
        ("Al día", "MP2", 275),
    )
    groups = {
        "Vencido MP1": "vencido",
        "Próximo MP2": "proximo",
        "Corresponde MP3": "vencido",
        "Al día": "al_dia",
    }
    priority = {"vencido": 1, "proximo": 2, "al_dia": 6}
    rows = [
        dict(padron=f"{i:03d}", preventive_state=state, next_maintenance_type=mp, remaining_km=km)
        for i, (state, mp, km) in enumerate(profiles * 20 + profiles[:1])
    ]
    requests = []

    def respond(request):
        params = request.url.params
        requests.append(params.get("calculation_id"))
        identity = params.get("calculation_id") or ("A" if len(requests) == 1 else "B")
        states = params.get_list("states")
        exact, mps = params.get("state"), params.get_list("next_mp")
        selected = [
            row
            for row in rows
            if (not states or groups.get(row["preventive_state"]) in states)
            and (not exact or row["preventive_state"] == exact)
            and (not mps or row["next_maintenance_type"] in mps)
        ]
        sort = params.get("sort")

        def remaining(row):
            return (row["remaining_km"] is None, row["remaining_km"] or 0, row["padron"])

        if sort == "padron_desc":
            selected = list(reversed(selected))
        elif sort == "remaining_asc":
            selected.sort(key=remaining)
        elif sort == "priority":
            selected.sort(
                key=lambda row: (
                    priority.get(groups.get(row["preventive_state"]), 7),
                    remaining(row),
                )
            )
        offset = int(params.get("offset", "0"))
        return httpx.Response(
            200,
            json={
                "calculation_id": identity,
                "items": selected[offset : offset + 100],
                "total": len(selected),
                "states": list(groups),
                "state_options": [{"label": "Vencidos"}],
                "next_mps": ["MP1", "MP2", "MP3"],
                "sort_options": [{"label": "Padrón"}],
                "fleet_total": 101,
                "alert_total": 0,
            },
        )

    client = httpx.Client(transport=httpx.MockTransport(respond), base_url="http://test")
    monkeypatch.setattr(check_panel_filters.httpx, "Client", lambda **kwargs: client)
    check_panel_filters.main()
    report = json.loads(capsys.readouterr().out)
    assert report["calculation_id"] == "A" and report["vehicles"] == 101
    assert report["comparisons"] == 13 and report["differences"] == 0
    assert requests == [None, *(["A"] * (len(requests) - 1))]
