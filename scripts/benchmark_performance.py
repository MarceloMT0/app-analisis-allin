"""Bounded localhost read benchmark; private request paths stay in ignored evidence."""

import argparse
import json
import math
import statistics
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from time import perf_counter
from urllib.parse import quote, urlparse

import httpx

ROUTES = [
    ("health", "/health"),
    ("preventive-panel", "/preventivos/panel?limit=25"),
    ("preventive-vehicle", "/preventivos/padrones/{padron}"),
    ("maintenance-package", "/preventivos/padrones/{padron}/plan-mantenimiento"),
    ("alerts", "/preventivos/alertas"),
    ("ficha-fleet", "/ficha/padrones?limit=25"),
    ("ficha-vehicle", "/ficha/padrones/{padron}"),
    ("ficha-components", "/ficha/componentes?limit=25"),
    (
        "critical-comparison",
        "/ficha/componentes/comparacion?component=ACEITE%20MOTOR&system=MOTOR&component=FILTRO%20ACEITE&system=MOTOR",
    ),
    (
        "ficha-component-detail",
        "/ficha/componentes/detalle?component=ACEITE%20MOTOR&system=MOTOR",
    ),
    ("technical-profile", "/ficha/padrones/{padron}/datos-tecnicos"),
    ("technical-catalog", "/ficha/catalogo-tecnico"),
    ("components-groups", "/preventivos/componentes/agrupados?limit=50"),
    ("components-codes", "/preventivos/componentes?limit=50"),
    (
        "component-detail",
        "/preventivos/componentes/agrupados/detalle?component=ACEITE%20MOTOR",
    ),
    (
        "component-inbox-legacy",
        "/preventivos/componentes/mesa?component=ACEITE%20MOTOR&system=MOTOR",
    ),
    (
        "component-inbox",
        "/preventivos/componentes/mesa/bandeja?component=ACEITE%20MOTOR&system=MOTOR",
    ),
    (
        "component-inbox-nomatch",
        "/preventivos/componentes/mesa/bandeja?component=ACEITE%20MOTOR&system=MOTOR&query=ZZZ-NO-MATCH",
    ),
    (
        "component-configuration",
        "/preventivos/componentes/mesa/configuracion?component=ACEITE%20MOTOR&system=MOTOR",
    ),
    (
        "compatibility",
        "/preventivos/componentes/compatibilidades?component=ACEITE%20MOTOR&limit=1",
    ),
    (
        "compatibility-configuration",
        "/preventivos/componentes/compatibilidades/configuracion?component=ACEITE%20MOTOR",
    ),
    ("component-history", "/preventivos/componentes/historial"),
    ("compatibility-proposals", "/preventivos/componentes/compatibilidades/propuestas"),
    ("recent-outputs", "/preventivos/componentes/mesa/salidas?component=ACEITE%20MOTOR"),
    ("code-search", "/preventivos/componentes?query=ACEITE&limit=50"),
    ("family-plans", "/preventivos/componentes/planes"),
    ("analysis-general", "/analisis/general"),
    ("analysis-component", "/analisis/componentes?component=ACEITE%20MOTOR&system=MOTOR"),
    ("historical-life", "/analisis/vida-historica?component=ACEITE%20MOTOR&system=MOTOR"),
    ("repeated-outputs", "/analisis/salidas-repetidas?limit=25"),
    ("projection-legacy", "/proyeccion/preventiva"),
    ("projection-summary", "/proyeccion/preventiva/resumen"),
    (
        "projection-vehicles",
        "/proyeccion/preventiva/vehiculos?calculation_id={calculation}",
    ),
    ("projection-demand", "/proyeccion/preventiva/demanda?calculation_id={calculation}"),
    ("publication-state", "/preventivos/publicaciones/estado"),
    ("imports", "/preventivos/importaciones/excel"),
    ("analysis-panel-options", "/analisis/panel/opciones?calculation_id={calculation}"),
    ("analysis-panel-summary", "/analisis/panel/resumen?calculation_id={calculation}"),
    ("analysis-panel-components", "/analisis/panel/ranking?calculation_id={calculation}"),
    (
        "analysis-panel-buses",
        "/analisis/panel/ranking?calculation_id={calculation}&dimension=padron",
    ),
]
PARALLEL_ROUTES = {"component-detail", "component-inbox", "compatibility-configuration"}
CRITICAL_ROUTES = PARALLEL_ROUTES | {"ficha-components"}


def _arguments():
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="http://127.0.0.1:8002")
    parser.add_argument("--samples", type=int, default=20)
    parser.add_argument("--critical-samples", type=int, default=100)
    parser.add_argument(
        "--read-only", action="store_true", help="Only GET requests; omit simulations"
    )
    parser.add_argument("--only", action="append", help="Measure only these operation labels")
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("data/local/performance-optimization-20261022/http.json"),
    )
    args = parser.parse_args()
    if urlparse(args.base).hostname not in {"localhost", "127.0.0.1"}:
        raise ValueError("Only localhost benchmarks are supported")
    if not 1 <= args.samples <= 200 or not 1 <= args.critical_samples <= 200:
        raise ValueError("Samples must be between 1 and 200")
    args.output = args.output.resolve()
    if not args.output.is_relative_to(Path("data/local").resolve()):
        raise ValueError("Evidence must remain under data/local")
    return args


def _select_routes(labels):
    if not labels:
        return ROUTES
    requested = set(labels)
    unknown = requested - {label for label, _ in ROUTES}
    if unknown:
        raise ValueError("Unknown operation labels: " + ", ".join(sorted(unknown)))
    return [(label, path) for label, path in ROUTES if label in requested]


def _publication_scope(client, routes, read_only):
    if read_only and all(label == "health" for label, _ in routes):
        return None, None, None
    fleet = client.get("/ficha/padrones?limit=1")
    fleet.raise_for_status()
    payload = fleet.json()
    if not payload["items"]:
        raise ValueError("No published vehicle is available for the benchmark")
    projection = client.get("/proyeccion/preventiva/resumen")
    projection.raise_for_status()
    return (
        payload["batch_key"],
        quote(payload["items"][0]["padron"], safe=""),
        projection.json()["calculation_id"],
    )


def _measure(connection, path):
    start = perf_counter()
    response = connection.get(path)
    return {
        "ms": round((perf_counter() - start) * 1000, 3),
        "status": response.status_code,
        "bytes": len(response.content),
        "wire_bytes": response.num_bytes_downloaded,
        "encoding": response.headers.get("content-encoding"),
        "server_timing": response.headers.get("server-timing"),
    }


def _benchmark_read(client, label, path, args):
    cold = _measure(client, path)
    _measure(client, path)
    count = args.critical_samples if label in CRITICAL_ROUTES else args.samples
    samples = [_measure(client, path) for _ in range(count)]
    times = sorted(row["ms"] for row in samples)
    row = {
        "label": label,
        "path": path,
        "first_request": cold,
        "samples": samples,
        "median_ms": statistics.median(times),
        "min_ms": min(times),
        "max_ms": max(times),
    }
    if count >= 100:
        row["p95_ms"] = times[math.ceil(0.95 * count) - 1]
    return row


def _benchmark_simulation(client, count):
    # The POST is the non-persisting simulation used by the audit protocol.
    policies = client.get(
        "/preventivos/componentes/compatibilidades/configuracion?component=ACEITE%20MOTOR"
    ).json()["policies"]
    policy = policies[0]
    payload = {
        key: policy[key] for key in ("component", "system", "code", "alternatives", "exclusions")
    }
    samples = []
    for _ in range(count):
        started = perf_counter()
        response = client.post("/preventivos/componentes/compatibilidades/simular", json=payload)
        if response.status_code != 200:
            raise RuntimeError("Invalid simulation response")
        samples.append(
            {
                "ms": (perf_counter() - started) * 1000,
                "status": response.status_code,
                "bytes": len(response.content),
                "wire_bytes": response.num_bytes_downloaded,
            }
        )
    return {"samples": samples, "median_ms": statistics.median(sample["ms"] for sample in samples)}


def _parallel_reads(base, routes):
    def read(path):
        with httpx.Client(base_url=base, timeout=30, trust_env=False) as connection:
            return _measure(connection, path)

    with ThreadPoolExecutor(max_workers=3) as pool:
        return list(pool.map(read, (path for label, path in routes if label in PARALLEL_ROUTES)))


def _report(args, client, routes):
    batch_key, padron, calculation = _publication_scope(client, routes, args.read_only)
    paths = [(label, path.format(padron=padron, calculation=calculation)) for label, path in routes]
    report = {
        "protocol": {
            "samples": args.samples,
            "critical_samples": args.critical_samples,
            "warmups": 2,
            "encoding": "negotiated gzip",
            "clock": "perf_counter",
        },
        "batch_key": batch_key,
        "calculation_id": calculation,
        "operations": [],
    }
    for label, path in paths:
        row = _benchmark_read(client, label, path, args)
        report["operations"].append(row)
        args.output.write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(label, round(row["median_ms"], 2), "ms", row["samples"][-1]["status"], flush=True)
        if any(sample["status"] != 200 for sample in row["samples"]):
            raise RuntimeError("Invalid response in " + label)
    if not args.read_only:
        report["simulation"] = _benchmark_simulation(client, args.samples)
        print("simulation", round(report["simulation"]["median_ms"], 2), "ms", flush=True)
        report["simultaneous"] = _parallel_reads(args.base, paths)
        args.output.write_text(json.dumps(report, indent=2), encoding="utf-8")


def main():
    args = _arguments()
    routes = _select_routes(args.only)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with httpx.Client(base_url=args.base, timeout=30, trust_env=False) as client:
        _report(args, client, routes)


if __name__ == "__main__":
    main()
