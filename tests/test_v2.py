import pytest
from pydantic import ValidationError

from dip.plans import Measurement


@pytest.mark.parametrize(
    "extra",
    [
        {"query": "forbidden"},
        {"median_ms": float("nan")},
        {"access": "OTHER"},
        {"cost": -1},
    ],
)
def test_plan_has_no_untrusted_fields(extra: dict) -> None:
    values = dict(rows=1, access="ref", cost=1, median_ms=1)
    with pytest.raises(ValidationError):
        Measurement.model_validate(values | extra)
