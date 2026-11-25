from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime
from pathlib import Path
from threading import Barrier
from types import SimpleNamespace

from allin_imports import captures
from openpyxl import Workbook


def test_concurrent_staging_of_same_receipt_reuses_complete_packet(tmp_path, monkeypatch):
    source = tmp_path / "source.xlsx"
    workbook = Workbook()
    workbook.active.append(captures.STOCK_HEADERS)
    workbook.save(source)
    workbook.close()
    inbox = tmp_path / "inbox"
    monkeypatch.setattr(captures.shutil, "disk_usage", lambda _: SimpleNamespace(free=32 * 1024**3))
    both_ready = Barrier(2)
    rename = Path.rename

    def publish(path, target):
        if path.name.startswith(".pending-"):
            both_ready.wait(timeout=10)
        return rename(path, target)

    monkeypatch.setattr(Path, "rename", publish)
    args = (inbox, "stock", source, date.today(), datetime.now(UTC), "one-receipt", {})
    with ThreadPoolExecutor(max_workers=2) as pool:
        pending = [pool.submit(captures.stage_capture, *args, stable_seconds=0) for _ in range(2)]
        first, second = [stage.result() for stage in pending]

    assert first == second
    assert list(inbox.iterdir()) == [first]
    assert captures.verify_packet(first).receipt_id == "one-receipt"
