import importlib.util
import sys
from pathlib import Path
from types import SimpleNamespace
from uuid import UUID

from allin_persistence.stock import stock_scope_key

spec = importlib.util.spec_from_file_location(
    "stock_compaction", Path("scripts/office/stock_compaction.py")
)
compaction = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = compaction
spec.loader.exec_module(compaction)


def test_compaction_leaves_origin_when_alias_has_a_different_scope(monkeypatch):
    origin, alias = UUID(int=1), UUID(int=2)
    old = {"warehouses": ["A"], "sectors": {"A": ["1"]}}
    expanded = {"warehouses": ["A", "B"], "sectors": {"A": ["1"]}}
    publications = [
        SimpleNamespace(id=origin, origin=origin, payload=old, has_shared=False),
        SimpleNamespace(id=alias, origin=origin, payload=expanded, has_shared=False),
    ]
    source = SimpleNamespace(execute=lambda _: publications)

    def unexpected_comparison(*_):
        raise AssertionError("El origen con ámbitos diferentes debe conservar sus filas.")

    monkeypatch.setattr(compaction, "_compare_horizon", unexpected_comparison)

    assert compaction.verify_shared_reviews(source) == []


def test_compaction_leaves_horizon_when_one_scope_has_incomplete_equivalence():
    run = UUID(int=1)
    scopes = frozenset({compaction.CANONICAL, stock_scope_key("A", "1")})
    canonical = SimpleNamespace(first="000000000", last="000000001", row_count=2)
    missing = SimpleNamespace(equal_rows=1, differences=1, bytes=50)

    def execute(statement, _):
        if statement is compaction._CANONICAL_COUNT:
            return SimpleNamespace(one_or_none=lambda: canonical)
        return SimpleNamespace(one=lambda: missing)

    source = SimpleNamespace(execute=execute)

    assert compaction._compare_horizon(source, run, 30, scopes) is None
