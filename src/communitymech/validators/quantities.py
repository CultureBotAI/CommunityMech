"""Native checks for measurements beyond LinkML's numeric type constraint."""

import math
from collections.abc import Iterator

# Only SoilDescriptor properties whose schema range is Quantity.
QUANTITY_FIELDS = ("sampling_depth", "sieve_size", "ph", "water_content", "organic_carbon")


def nonfinite_quantities(record: object) -> Iterator[str]:
    """Yield field paths for non-finite YAML floats. The schema checks shape and nulls."""
    if not isinstance(record, dict) or not isinstance(record.get("soils"), list):
        return
    for index, soil in enumerate(record["soils"]):
        if not isinstance(soil, dict):
            continue
        for field in QUANTITY_FIELDS:
            quantity = soil.get(field)
            if isinstance(quantity, dict):
                value = quantity.get("value")
                if isinstance(value, float) and not math.isfinite(value):
                    yield f"soils[{index}].{field}.value"
