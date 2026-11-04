"""Life assigned by external work; independent of warehouse quantities."""

from collections import Counter
from math import isfinite


def odometer_reference(total, reading_date, performed_on):
    """Last imported cumulative reading at/before the work date, without extrapolation."""
    usable = (
        reading_date is not None
        and reading_date <= performed_on
        and total is not None
        and isfinite(float(total))
        and 0 <= float(total) <= 100_000_000
    )
    return {
        "odometer_km": float(total) if usable else None,
        "reading_date": reading_date if usable else None,
        "exact_date": usable and reading_date == performed_on,
    }


def renewal_life(base, condition, explicit=None):
    if condition not in {"new", "repair"}:
        raise ValueError("Selecciona reparación o reemplazo nuevo.")
    life = (
        explicit
        if explicit is not None
        else (float(base) * (1 if condition == "new" else 0.5) if base else None)
    )
    if life is None or not isfinite(float(life)) or not 0 < float(life) <= 10_000_000:
        raise ValueError("Indica una vida válida en km; no hay frecuencia automática utilizable.")
    return float(life)


def adapt_frequencies(families):
    """Most frequent known value, explicit differences and unknowns, no inference."""
    counts = Counter(float(v) for codes in families.values() for v in codes.values() if v)
    general = min(counts, key=lambda v: (-counts[v], v)) if counts else None
    return general, {
        family: {code: value for code, value in codes.items() if value != general or value is None}
        for family, codes in families.items()
        if any(value != general or value is None for value in codes.values())
    }
