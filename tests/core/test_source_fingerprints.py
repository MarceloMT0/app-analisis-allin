import json
from datetime import date, datetime, time
from decimal import Decimal
from hashlib import sha256

import pytest
from allin_core.source_fingerprints import SourceScopes, digest_sale, odometer_digest, source_value


def _row_digest(rows):
    digest = sha256()
    for row in rows:
        encoded = json.dumps(row, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
        digest.update((encoded + "\n").encode("utf-8"))
    return digest.hexdigest()


def test_odometer_uses_canonical_json_for_an_older_row_without_a_source_position():
    day = date(2026, 11, 25)
    rows = [(day, Decimal("12.0"), None)]

    assert odometer_digest(rows) == sha256(b'["2026-11-25",12.0,null]\n').hexdigest()
    with pytest.raises(ValueError, match="Out of range float values"):
        odometer_digest([(day, float("inf"), 2)])


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (None, None),
        (True, True),
        (800, 800),
        (" 800 ", " 800 "),
        (1.25, 1.25),
        (float("nan"), None),
        (float("inf"), None),
        (Decimal("7.1250"), "7.1250"),
        (date(2026, 11, 25), "2026-11-25"),
        (datetime(2026, 11, 25, 12, 30), "2026-11-25T12:30:00"),
        (time(12, 30), "12:30:00"),
    ],
)
def test_source_value_preserves_canonical_payload_types(value, expected):
    normalized = source_value(value)

    assert normalized == expected
    assert type(normalized) is type(expected)


def test_sale_scope_retains_multiplicity_and_provenance_but_shares_operational_digest():
    payload = {
        "Orden Mantenimiento": "OT-1",
        "Padron": "800",
        "Codigo Producto": "P.N",
        "Descripcion": "Aceite",
        "Fecha Movimiento": date(2026, 11, 25),
        "Sede": "Primera",
    }
    first = SourceScopes("Salidas")
    other_site = SourceScopes("Salidas")
    full, operational = sha256(), sha256()
    for number in (2, 4):
        first.add(number, payload)
        other_site.add(number, {**payload, "Sede": "Segunda"})
        digest_sale(full, operational, number, {k: source_value(v) for k, v in payload.items()})

    manifest = first.manifest()
    erp = manifest["erp"]
    assert erp["digest"] == full.hexdigest()
    assert erp["operational_digest"] == operational.hexdigest()
    assert erp["operational_digest"] == other_site.manifest()["erp"]["operational_digest"]
    assert erp["digest"] != other_site.manifest()["erp"]["digest"]
    assert erp["code_rows"]["P.N"] == [2, 4]
    assert erp["dates"] == {"2026-11-25": 2}
    assert manifest["scopes"][0][0] == ("OT-1", "800")
    assert manifest["scopes"][0][1][1:] == [2, "2026-11-25", "2026-11-25"]


def test_mileage_scope_keeps_observations_including_invalid_date_and_separates_blocks():
    rows = [
        (
            number,
            {"PADRON": "800", "FECHA": True if number == 2 else "2026-11-25", "RECORRIDO": 50},
        )
        for number in range(2, 4099)
    ]
    mileage = SourceScopes("Kilometraje")
    for number, payload in rows:
        mileage.add(number, payload)

    result = mileage.manifest()
    assert result == {
        "blocks": [_row_digest(rows[:4096]), _row_digest(rows[4096:])],
        "scopes": [[("800",), [_row_digest(rows), 4097, "2026-11-25", "2026-11-25"]]],
    }


def test_order_scope_normalizes_keys_while_hashing_ordered_source_rows_with_duplicates():
    recent = {
        "Orden Mantenimiento": " OT-1 ",
        "Padron": 800.0,
        "Codigo Producto": " p.n ",
        "Descripcion": "Aceité",
        "Fecha Movimiento": "2026-11-28",
    }
    earlier = {
        **recent,
        "Orden Mantenimiento": "OT-1",
        "Padron": "800",
        "Codigo Producto": "P.N",
        "Fecha Movimiento": "2026-11-25",
    }
    other = {"Orden Mantenimiento": "OT-2", "Padron": "801", "Fecha Movimiento": None}
    rows = [(2, other), (3, recent), (5, earlier), (6, earlier)]
    source = SourceScopes("Salidas")
    copied = SourceScopes("Salidas")
    reordered = SourceScopes("Salidas")
    for number, payload in rows:
        source.add(number, payload)
        copied.add(number, dict(reversed(tuple(payload.items()))))
    for number, payload in reversed(rows):
        reordered.add(number, payload)

    original = source.manifest()
    assert copied.manifest() == original
    assert original["blocks"] == [original["erp"]["digest"]] == [_row_digest(rows)]
    assert original["scopes"] == [
        [("OT-1", "800"), [_row_digest(rows[1:]), 3, "2026-11-25", "2026-11-28"]],
        [("OT-2", "801"), [_row_digest(rows[:1]), 1, "", ""]],
    ]
    assert original["erp"]["code_rows"] == {"P.N": [3, 5, 6]}
    assert original["erp"]["dates"] == {"2026-11-25": 2, "2026-11-28": 1}
    backward = reordered.manifest()
    assert backward["blocks"] == [_row_digest(reversed(rows))]
    assert backward["blocks"] != original["blocks"]
    assert backward["erp"]["code_rows"] == {"P.N": [6, 5, 3]}
