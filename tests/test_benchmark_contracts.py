import json
import sys
from contextlib import nullcontext
from types import SimpleNamespace

import httpx
import pytest
from test_operational_cli import load_cli as load_cli


@pytest.mark.parametrize("samples", [1, 200])
def test_benchmark_accepts_both_sample_boundaries(load_cli, monkeypatch, samples):
    command = load_cli("benchmark_performance")
    monkeypatch.setattr(
        sys,
        "argv",
        ["benchmark_performance.py", "--samples", str(samples), "--critical-samples", str(samples)],
    )
    args = command._arguments()
    assert args.samples == args.critical_samples == samples


def test_benchmark_rejects_zero_critical_samples(load_cli, monkeypatch):
    command = load_cli("benchmark_performance")
    monkeypatch.setattr(sys, "argv", ["benchmark_performance.py", "--critical-samples", "0"])
    with pytest.raises(ValueError, match="Samples must be between 1 and 200"):
        command._arguments()


def test_benchmark_read_only_routes_resolve_the_published_scope(load_cli):
    command = load_cli("benchmark_performance")

    def respond(message):
        if message.url.path == "/ficha/padrones":
            return httpx.Response(200, json={"batch_key": "batch", "items": [{"padron": "A/1"}]})
        assert message.url.path == "/proyeccion/preventiva/resumen"
        return httpx.Response(200, json={"calculation_id": "run"})

    with httpx.Client(base_url="http://local", transport=httpx.MockTransport(respond)) as client:
        routes = [("preventive-vehicle", "/preventivos/padrones/{padron}")]
        assert command._publication_scope(client, routes, True) == ("batch", "A%2F1", "run")


def test_benchmark_records_elapsed_milliseconds_for_reads_and_simulation(load_cli, monkeypatch):
    command = load_cli("benchmark_performance")
    moments = iter([2, 2.5, 4, 4.125])
    monkeypatch.setattr(command, "perf_counter", lambda: next(moments))
    policy = {"component": "C", "system": "S", "code": "1", "alternatives": [], "exclusions": []}

    def respond(message):
        if message.url.path.endswith("configuracion"):
            return httpx.Response(200, json={"policies": [policy]})
        return httpx.Response(200, content=b"ok")

    with httpx.Client(base_url="http://local", transport=httpx.MockTransport(respond)) as client:
        result = command._measure(client, "/health")
        assert result["ms"] == 500 and result["bytes"] == 2
        samples = command._benchmark_simulation(client, 1)
        assert samples["median_ms"] == samples["samples"][0]["ms"] == 125


def test_benchmark_flushes_the_last_sample_and_keeps_evidence_on_failure(
    load_cli, monkeypatch, tmp_path
):
    command = load_cli("benchmark_performance")
    report = tmp_path / "report.json"
    args = SimpleNamespace(read_only=True, samples=2, critical_samples=2, output=report)
    row = {"median_ms": 2.5, "samples": [{"status": 500}, {"status": 200}]}
    console = []
    monkeypatch.setattr(command, "_benchmark_read", lambda *_: row)
    monkeypatch.setattr(
        command, "print", lambda *args, **options: console.append((args, options)), raising=False
    )

    with pytest.raises(RuntimeError, match="Invalid response in health"):
        command._report(args, object(), [("health", "/health")])

    assert console == [(("health", 2.5, "ms", 200), {"flush": True})]
    assert json.loads(report.read_text("utf-8"))["operations"] == [row]


def test_benchmark_reuses_output_directory_and_disables_proxy_in_all_clients(
    load_cli, monkeypatch, tmp_path
):
    command = load_cli("benchmark_performance")
    monkeypatch.chdir(tmp_path)
    destination = tmp_path / "data/local/report.json"
    destination.parent.mkdir(parents=True)
    monkeypatch.setattr(sys, "argv", ["benchmark_performance.py", "--output", str(destination)])
    clients, console = [], []

    def client(**options):
        clients.append(options)
        return nullcontext(object())

    monkeypatch.setattr(command.httpx, "Client", client)
    monkeypatch.setattr(command, "_publication_scope", lambda *_: ("batch", "1", "run"))
    monkeypatch.setattr(
        command, "_benchmark_read", lambda *_: {"median_ms": 3, "samples": [{"status": 200}]}
    )
    monkeypatch.setattr(command, "_benchmark_simulation", lambda *_: {"median_ms": 1})
    monkeypatch.setattr(command, "_measure", lambda _client, path: {"path": path})
    monkeypatch.setattr(
        command, "print", lambda *args, **options: console.append((args, options)), raising=False
    )

    command.main()

    assert len(clients) == 1 + len(command.PARALLEL_ROUTES)
    assert all(client["trust_env"] is False for client in clients)
    assert console[-1] == (("simulation", 1, "ms"), {"flush": True})
    assert json.loads(destination.read_text("utf-8"))["simulation"] == {"median_ms": 1}
