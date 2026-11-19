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


def main():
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
    if "data/local" not in args.output.resolve().as_posix():
        raise ValueError("Evidence must remain under data/local")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with httpx.Client(base_url=args.base, timeout=30, trust_env=False) as client:
        fleet = client.get("/ficha/padrones?limit=1").json()
        padron = quote(fleet["items"][0]["padron"])
        projection = client.get("/proyeccion/preventiva/resumen").json()
        calculation = projection["calculation_id"]
        routes = [
            ("health", "/health"),
            ("preventive-panel", "/preventivos/panel?limit=25"),
            ("preventive-vehicle", f"/preventivos/padrones/{padron}"),
            ("maintenance-package", f"/preventivos/padrones/{padron}/plan-mantenimiento"),
            ("alerts", "/preventivos/alertas"),
            ("ficha-fleet", "/ficha/padrones?limit=25"),
            ("ficha-vehicle", f"/ficha/padrones/{padron}"),
            ("ficha-components", "/ficha/componentes?limit=25"),
            (
                "critical-comparison",
                "/ficha/componentes/comparacion?component=ACEITE%20MOTOR&system=MOTOR&component=FILTRO%20ACEITE&system=MOTOR",
            ),
            (
                "ficha-component-detail",
                "/ficha/componentes/detalle?component=ACEITE%20MOTOR&system=MOTOR",
            ),
            ("technical-profile", f"/ficha/padrones/{padron}/datos-tecnicos"),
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
                f"/proyeccion/preventiva/vehiculos?calculation_id={calculation}",
            ),
            ("projection-demand", f"/proyeccion/preventiva/demanda?calculation_id={calculation}"),
            ("publication-state", "/preventivos/publicaciones/estado"),
            ("imports", "/preventivos/importaciones/excel"),
            ("analysis-panel-options", f"/analisis/panel/opciones?calculation_id={calculation}"),
            ("analysis-panel-summary", f"/analisis/panel/resumen?calculation_id={calculation}"),
            ("analysis-panel-components", f"/analisis/panel/ranking?calculation_id={calculation}"),
            (
                "analysis-panel-buses",
                f"/analisis/panel/ranking?calculation_id={calculation}&dimension=padron",
            ),
        ]
        if args.only:
            unknown = set(args.only) - {label for label, _ in routes}
            if unknown:
                raise ValueError("Unknown operation labels: " + ", ".join(sorted(unknown)))
            routes = [(label, path) for label, path in routes if label in args.only]

        def measure(connection, path):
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

        report = {
            "protocol": {
                "samples": args.samples,
                "critical_samples": args.critical_samples,
                "warmups": 2,
                "encoding": "negotiated gzip",
                "clock": "perf_counter",
            },
            "batch_key": fleet["batch_key"],
            "calculation_id": calculation,
            "operations": [],
        }
        critical = {
            "component-detail",
            "component-inbox",
            "compatibility-configuration",
            "ficha-components",
        }
        for label, path in routes:
            cold = measure(client, path)
            measure(client, path)
            count = args.critical_samples if label in critical else args.samples
            samples = [measure(client, path) for _ in range(count)]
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
            report["operations"].append(row)
            args.output.write_text(json.dumps(report, indent=2), encoding="utf-8")
            print(label, round(row["median_ms"], 2), "ms", samples[-1]["status"], flush=True)
            if any(sample["status"] != 200 for sample in samples):
                raise RuntimeError("Invalid response in " + label)
        if args.read_only:
            return
        # The only POST is the non-persisting simulation, matching the audit protocol.
        policies = client.get(
            "/preventivos/componentes/compatibilidades/configuracion?component=ACEITE%20MOTOR"
        ).json()["policies"]
        policy = policies[0]
        payload = {
            "component": policy["component"],
            "system": policy["system"],
            "code": policy["code"],
            "alternatives": policy["alternatives"],
            "exclusions": policy["exclusions"],
        }
        simulations = []
        for _ in range(args.samples):
            started = perf_counter()
            response = client.post(
                "/preventivos/componentes/compatibilidades/simular", json=payload
            )
            if response.status_code != 200:
                raise RuntimeError("Invalid simulation response")
            simulations.append(
                {
                    "ms": (perf_counter() - started) * 1000,
                    "status": response.status_code,
                    "bytes": len(response.content),
                    "wire_bytes": response.num_bytes_downloaded,
                }
            )
        report["simulation"] = {
            "samples": simulations,
            "median_ms": statistics.median(s["ms"] for s in simulations),
        }
        print("simulation", round(report["simulation"]["median_ms"], 2), "ms", flush=True)
        paths = [
            path
            for label, path in routes
            if label in {"component-detail", "component-inbox", "compatibility-configuration"}
        ]

        def parallel_read(path):
            with httpx.Client(base_url=args.base, timeout=30, trust_env=False) as connection:
                return measure(connection, path)

        with ThreadPoolExecutor(max_workers=3) as pool:
            report["simultaneous"] = list(pool.map(parallel_read, paths))
        args.output.write_text(json.dumps(report, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
