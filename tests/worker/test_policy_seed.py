import json
import sys

import pytest
from allin_worker.policy_seed import run_policy_seed


@pytest.mark.parametrize("apply", [False, True])
def test_policy_seed_cli_preserves_readable_spanish_and_passes_apply_mode(
    monkeypatch, capsys, apply
):
    monkeypatch.setattr(sys, "argv", ["seed-policies", *(["--apply"] if apply else [])])

    def seed(*, apply):
        return {"applied": apply, "área": "Mantenimiento"}

    run_policy_seed(seed, "Políticas de prueba", "Guarda los cambios")
    output = capsys.readouterr().out
    assert "área" in output
    assert json.loads(output) == {"applied": apply, "área": "Mantenimiento"}
