import hashlib
import json
from contextlib import nullcontext
from types import SimpleNamespace
from uuid import uuid4

import pytest
from allin_persistence import Actor, CompatibilitySubject, DerivedCompatibility, RecalculationJob
from allin_persistence.performance_models import CalculationProductReference
from test_analysis_outputs import seed
from test_compatibility_api import db as db
from test_operational_cli import load_cli as load_cli


def test_reuse_checker_digests_utf8_keys_and_reads_the_frozen_product_source(load_cli, db):
    command = load_cli("check_calculation_reuse")
    canonical = '{"a":"VÁLVULA","z":2}'.encode()
    assert command.digest({"z": 2, "a": "VÁLVULA"}) == hashlib.sha256(canonical).hexdigest()

    factory, _, batch = db
    origin = seed(factory, batch, 1)
    selected = seed(factory, batch, 0)
    with factory.begin() as session:
        session.add(
            CalculationProductReference(
                calculation_run_id=selected,
                source_run_id=origin,
                product="analysis",
                signature="test",
            )
        )
    expected = command.products(factory, origin)["analysis"]
    assert expected["count"] == 1 and expected["source_run_id"] == str(origin)
    assert command.products(factory, selected)["analysis"] == expected


def test_reuse_checker_accepts_only_the_local_analysis_copy(load_cli):
    command = load_cli("check_calculation_reuse")
    assert command._same_local_copy("postgresql://localhost:5434/allin_analisis")
    assert command._same_local_copy("postgresql://127.0.0.1:5434/allin_analisis")
    assert not command._same_local_copy("postgresql://localhost:5432/allin_analisis")
    assert not command._same_local_copy("postgresql://localhost:5434/office")
    assert not command._same_local_copy("postgresql://office.invalid:5434/allin_analisis")


def test_reuse_checker_fingerprints_only_rows_of_the_pinned_compatibility_run(load_cli, db):
    command = load_cli("check_calculation_reuse")
    factory, _, batch = db
    selected, other = seed(factory, batch, 0), seed(factory, batch, 0)
    subject = uuid4()
    selected_payload = {"fixture": "selected evidence"}
    with factory.begin() as session:
        session.add(CompatibilitySubject(id=subject, component="FILTRO", system="MOTOR"))
        for run, payload in ((selected, selected_payload), (other, {"fixture": "other"})):
            session.add(
                DerivedCompatibility(
                    calculation_run_id=run,
                    padron="1",
                    code="X",
                    batch_id=batch,
                    subject_id=subject,
                    component="FILTRO",
                    system="MOTOR",
                    state="compatible",
                    payload=payload,
                )
            )
    with factory() as session:
        connection = session.connection().connection.driver_connection
        connection.create_function("pg_column_size", 1, lambda value: len(value.encode()))
        result = command._compatibility_fingerprint(session, selected)
    assert result == (
        command.digest([selected_payload]),
        len(json.dumps(selected_payload).encode()),
    )


def test_reuse_checker_requires_no_active_operational_jobs(load_cli, db):
    command = load_cli("check_calculation_reuse")
    factory, _, batch = db
    actor = uuid4()
    with factory.begin() as session:
        session.add(Actor(id=actor, display_name="Fixture"))
        session.add(
            RecalculationJob(
                batch_id=batch, requested_by=actor, status="pending", job_type="preventive_status"
            )
        )
    with pytest.raises(RuntimeError, match="Pending operational jobs"):
        command._baseline(factory)


def test_reuse_checker_records_each_calculation_phase_and_elapsed_time(load_cli, monkeypatch):
    command = load_cli("check_calculation_reuse")
    times = iter([2, 3, 5, 8])
    checkpoints, messages = [], []
    monkeypatch.setattr(command, "perf_counter", lambda: next(times))
    monkeypatch.setattr(
        command,
        "calculate_preventivos",
        lambda *_, force_full: SimpleNamespace(calculation_run_id=int(force_full)),
    )
    monkeypatch.setattr(command, "products", lambda _, run: {"run": run})
    monkeypatch.setattr(
        command, "_write_report", lambda report: checkpoints.append(len(report["runs"]))
    )
    monkeypatch.setattr(
        command, "print", lambda *args, **options: messages.append((args, options)), raising=False
    )

    report = {"runs": []}
    assert command._timed_calculations("fixture", 42, None, report) == 0
    assert checkpoints == [1, 2]
    assert [(row["run_id"], row["seconds"]) for row in report["runs"]] == [("1", 1), ("0", 3)]
    assert all(options.get("flush") is True for _, options in messages)


@pytest.mark.parametrize("failure", ["same_inputs", "references", None])
def test_reuse_checker_rejects_mismatches_after_saving_the_report(
    load_cli, monkeypatch, tmp_path, failure
):
    command = load_cli("check_calculation_reuse")
    output = tmp_path / "reuse.json"

    def compare(_factory, report, _reused_id):
        report.update(
            equivalent=True,
            same_inputs=failure != "same_inputs",
            reused_products=[] if failure == "references" else sorted(command.EXPECTED_REFERENCES),
        )

    monkeypatch.setattr(command, "OUT", output)
    monkeypatch.setattr(command, "_baseline", lambda _: ("batch", "original"))
    monkeypatch.setattr(command, "products", lambda *_: {})
    monkeypatch.setattr(command, "_timed_calculations", lambda *_: "reuse")
    monkeypatch.setattr(command, "_product_comparison", compare)
    monkeypatch.setattr(
        command,
        "_compatibility_comparison",
        lambda _u, _b, _f, report: report.update(compatibility_equivalent=True),
    )
    console = []
    monkeypatch.setattr(
        command, "print", lambda *args, **options: console.append(options), raising=False
    )
    if failure:
        with pytest.raises(RuntimeError, match="Verification mismatch"):
            command._verify_reuse("fixture", None)
        assert console == []
    else:
        command._verify_reuse("fixture", None)
        assert console == [{"flush": True}]
    assert json.loads(output.read_text("utf-8"))["original_run_id"] == "original"


def test_reuse_checker_does_not_start_a_second_worker(load_cli, monkeypatch, tmp_path):
    command = load_cli("check_calculation_reuse")
    url = "postgresql://localhost:5434/allin_analisis"
    disposed = []
    engine = SimpleNamespace(dispose=lambda: disposed.append(True))
    monkeypatch.setattr(command, "get_settings", lambda: SimpleNamespace(database_url=url))
    monkeypatch.setattr(command, "build_engine", lambda _: engine)
    monkeypatch.setattr(command, "worker_lock", lambda _: nullcontext(False))
    monkeypatch.setattr(command, "OUT", tmp_path / "discard" / "report.json")

    with pytest.raises(RuntimeError, match="Worker busy"):
        command.main()
    assert disposed == [True] and not command.OUT.parent.exists()


def test_reuse_checker_accepts_an_existing_private_report_directory(
    load_cli, monkeypatch, tmp_path
):
    command = load_cli("check_calculation_reuse")
    url = "postgresql://localhost:5434/allin_analisis"
    checked, disposed = [], []
    engine = SimpleNamespace(dispose=lambda: disposed.append(True))
    monkeypatch.setattr(command, "get_settings", lambda: SimpleNamespace(database_url=url))
    monkeypatch.setattr(command, "build_engine", lambda _: engine)
    monkeypatch.setattr(command, "worker_lock", lambda _: nullcontext(True))
    monkeypatch.setattr(command, "OUT", tmp_path / "report.json")
    monkeypatch.setattr(command, "build_session_factory", lambda _: "factory")
    monkeypatch.setattr(command, "_verify_reuse", lambda *args: checked.append(args))

    command.main()

    assert checked == [(url, "factory")]
    assert disposed == [True]
