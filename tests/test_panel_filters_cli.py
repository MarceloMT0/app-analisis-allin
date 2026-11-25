import json
from pathlib import Path

import httpx


def test_check_panel_filters_freezes_the_publication_across_pages(monkeypatch, capsys):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    import check_panel_filters

    rows = [
        {
            "padron": f"{i:03d}",
            "preventive_state": "Vencido MP1",
            "next_maintenance_type": "MP1",
            "remaining_km": -25,
        }
        for i in range(101)
    ]
    requests = []

    def respond(request):
        params = request.url.params
        requests.append(params.get("calculation_id"))
        identity = params.get("calculation_id") or ("A" if len(requests) == 1 else "B")
        states = params.get_list("states")
        selected = rows if not states or "vencido" in states else []
        if params.get("sort") == "padron_desc":
            selected = list(reversed(selected))
        offset = int(params.get("offset", "0"))
        return httpx.Response(
            200,
            json={
                "calculation_id": identity,
                "items": selected[offset : offset + 100],
                "total": len(selected),
                "states": ["Vencido MP1"],
                "state_options": [{"label": "Vencidos"}],
                "next_mps": ["MP1"],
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
    assert requests == [None, *(["A"] * (len(requests) - 1))]
