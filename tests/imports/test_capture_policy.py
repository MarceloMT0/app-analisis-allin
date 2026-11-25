import json

import pytest
from allin_imports.capture_policy import SOURCES, automatic_sources, bridge_status


def test_automatic_sources_keeps_a_canonical_order_for_valid_declarations(tmp_path):
    assert automatic_sources(tmp_path) == SOURCES
    policy = tmp_path / "automatic-sources.json"
    policy.write_text('{"sources":["stock","kilometraje","stock"]}', encoding="utf-8-sig")
    assert automatic_sources(tmp_path) == ("kilometraje", "stock")


@pytest.mark.parametrize("payload", [[], None, {}, {"sources": "stock"}, {"sources": ["bad"]}])
def test_automatic_sources_rejects_invalid_declarations(tmp_path, payload):
    (tmp_path / "automatic-sources.json").write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ValueError, match="Politica de actualizacion automatica invalida"):
        automatic_sources(tmp_path)


@pytest.mark.parametrize("payload", ["invalid-json", "[]", "null"])
def test_bridge_status_ignores_missing_and_invalid_status_files(tmp_path, payload):
    assert bridge_status(tmp_path) == {}
    bridge = tmp_path / "bridge"
    bridge.mkdir()
    (bridge / "bridge-status.json").write_text(payload, encoding="utf-8")
    assert bridge_status(tmp_path) == {}


def test_bridge_status_accepts_only_source_status_objects(tmp_path):
    bridge = tmp_path / "bridge"
    bridge.mkdir()
    ready = {"status": "verified", "identity": "capture"}
    (bridge / "bridge-status.json").write_text(
        json.dumps({"kilometraje": ready, "stock": "verified", "salidas": []}), encoding="utf-8"
    )
    assert bridge_status(tmp_path) == {"kilometraje": ready}
