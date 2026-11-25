import logging
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from allin_persistence import stock
from allin_worker import calculate_preventivos as calculations
from allin_worker import main, office_ingestion, query_models


def test_work_uses_one_config_snapshot_per_iteration_and_prioritizes_calculation(
    tmp_path, monkeypatch, caplog
):
    calls = []
    reads = []
    source_root = tmp_path / "batches"
    settings = SimpleNamespace(
        app_env="analisis-base",
        allin_shared_root=tmp_path,
        allin_source_batch_root=source_root,
        allin_ingestion_enabled=True,
    )

    class Event:
        stopped = False

        def is_set(self):
            return self.stopped

        def wait(self, _interval):
            calls.append("wait")
            self.stopped = True

    class Session:
        def __enter__(self):
            return self

        def __exit__(self, *_):
            pass

        def commit(self):
            calls.append("commit")

    def next_result():
        yield SimpleNamespace(status="reused", calculation_run_id="old")
        yield SimpleNamespace(status="published", calculation_run_id="new")
        while True:
            yield None

    results = next_result()
    excel = iter((True, False))

    def get_settings():
        reads.append(1)
        return settings

    def ingest(url, shared, source):
        assert (url, shared, source) == ("sqlite://", tmp_path, source_root)
        calls.append("ingest")

    def calculate(_):
        calls.append("calculate")
        return next(results)

    def import_excel(url, source):
        assert (url, source) == ("sqlite://", source_root)
        calls.append("excel")
        return next(excel)

    monkeypatch.setattr(main, "Event", Event)
    monkeypatch.setattr(main, "get_worker_settings", get_settings)
    monkeypatch.setattr(calculations, "worker_resources", lambda _: (None, Session))
    monkeypatch.setattr(stock, "enqueue_stock", lambda _: calls.append("stock"))
    monkeypatch.setattr(office_ingestion, "process_office_ingestion", ingest)
    monkeypatch.setattr(main, "run_next_job", calculate)
    monkeypatch.setattr(main, "process_next_excel_import", import_excel)
    monkeypatch.setattr(main, "close_worker_resources", lambda: calls.append("close"))
    with caplog.at_level(logging.INFO):
        main.work("sqlite://")

    assert calls == [
        "ingest",
        "stock",
        "commit",
        "calculate",
        "ingest",
        "calculate",
        "ingest",
        "calculate",
        "excel",
        "ingest",
        "calculate",
        "excel",
        "wait",
        "close",
    ]
    assert "reutilizada: old" in caplog.text and "publicado: new" in caplog.text
    assert len(reads) == 4


@pytest.mark.parametrize(
    ("arguments", "expected", "output"),
    [
        ([], [], "usage"),
        (["prepare-queries"], [("prepare", "sqlite://")], '{"count": 3}'),
        (["import-batch", "QA"], [("import", Path("QA"), "sqlite://")], '{"result": 17}'),
        (["calculate-preventivos", "--full"], [("calculate", "sqlite://", True)], '{"result": 17}'),
        (["run-next"], [("next", "sqlite://")], "No hay recalculos pendientes."),
        (["work"], [("work", "sqlite://", Path("batches"))], ""),
    ],
)
def test_main_preserves_cli_commands(arguments, expected, output, monkeypatch, capsys):
    calls = []
    result = SimpleNamespace(model_dump_json=lambda **_: '{"result": 17}')
    settings = SimpleNamespace(database_url="sqlite://", allin_source_batch_root=Path("batches"))
    monkeypatch.setattr(sys, "argv", ["allin-worker", *arguments])
    monkeypatch.setattr(main, "get_worker_settings", lambda: settings)

    def recording(name, value):
        def record(*args, **kwargs):
            calls.append((name, *args, *kwargs.values()))
            return value

        return record

    monkeypatch.setattr(query_models, "prepare_queries", recording("prepare", {"count": 3}))
    monkeypatch.setattr(main, "import_batch", recording("import", result))
    monkeypatch.setattr(main, "calculate_preventivos", recording("calculate", result))
    monkeypatch.setattr(main, "run_next_job", recording("next", None))
    monkeypatch.setattr(main, "work", recording("work", None))
    main.main()
    assert calls == expected
    assert output in capsys.readouterr().out
