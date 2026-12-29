# SPDX-License-Identifier: MIT
"""``field.errors`` is shared by all instances: bounded, and only what was not raised."""

import pytest

from ux_valio import IntegerValidator, StringValidator


def _bind(field):
    return type("Owner", (), {"__annotations__": {"x": field.annotation}, "x": field})()


def test_a_raised_error_is_not_kept():
    field = StringValidator(max_length=3)
    box = _bind(field)
    with pytest.raises(ValueError):
        box.x = "too long"
    assert not field.errors


def test_swallowed_errors_are_bounded_and_hold_no_traceback():
    field = IntegerValidator(min_value=0, multiple_of=2, debug=False)
    box = _bind(field)
    for value in range(-101, 0, 2):  # two failures each
        box.x = value
    assert len(field.errors) == 20
    for err in field.errors:
        assert err.__traceback__ is err.__cause__ is err.__context__ is None
    box.x = 2
    assert not field.errors


def test_a_swallowed_conversion_error_drops_its_cause():
    from ux_valio import DecimalValidator

    field = DecimalValidator(debug=False)
    _bind(field).x = "no number"
    assert field.errors[-1].__cause__ is None and field.errors[-1].__context__ is None
