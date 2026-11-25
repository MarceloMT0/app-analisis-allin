from datetime import date
from hashlib import sha256

from allin_core.source_fingerprints import SourceScopes, digest_sale, source_value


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
    mileage = SourceScopes("Kilometraje")
    for number in range(2, 4099):
        mileage.add(
            number,
            {"PADRON": "800", "FECHA": True if number == 2 else "2026-11-25", "RECORRIDO": 50},
        )

    result = mileage.manifest()
    assert "erp" not in result and len(result["blocks"]) == 2
    assert result["scopes"][0][0] == ("800",)
    assert result["scopes"][0][1][1:] == [4097, "2026-11-25", "2026-11-25"]
