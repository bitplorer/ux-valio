# SPDX-License-Identifier: MIT
"""A nested value is checked a number of times that does not double with each level."""

from typing import TypedDict

import pytest

from ux_valio import StringValidator, Validator
from ux_valio.validators import leaves

DEPTH = 12
LIMIT = 200  # twice per level would be over 4,000
calls = []


class Leaf(type):
    def __instancecheck__(cls, value):
        calls.append(value)
        return value == "good"


class Text(metaclass=Leaf):
    pass


class One(TypedDict):
    text: Text
    child: "One | Two | None"


class Two(TypedDict):
    text: Text
    child: "One | Two | None"


def _count(value):
    calls.append(value)
    if value == "bad":
        raise ValueError("bad")


class Short(TypedDict):
    role: str = StringValidator(max_length=4)
    child: "Short | Long | None"

    @role.validator
    def count(self, value):
        _count(value)


class Long(TypedDict):
    role: str = StringValidator(max_length=9)
    child: "Short | Long | None"

    @role.validator
    def count(self, value):
        _count(value)


def _nest(key, outer, last):
    value = {key: last, "child": None}
    for _ in range(DEPTH):
        value = {key: outer, "child": value}
    return value


def _set(annotation, value):
    owner = type("Owner", (), {"__annotations__": {"x": annotation}, "x": Validator()})()
    calls.clear()
    owner.x = value
    return owner.x


def test_types_of_a_nested_union():
    assert _set(One | Two, _nest("text", "good", "good"))
    assert len(calls) < LIMIT
    with pytest.raises(TypeError):
        _set(One | Two, _nest("text", "good", "bad"))
    assert len(calls) < LIMIT


def test_rules_of_a_nested_union():
    # Every level fails the first member and passes the second.
    assert _set(Short | Long, _nest("role", "longer", "longer"))["role"] == "longer"
    assert len(calls) < LIMIT
    with pytest.raises(ValueError):
        _set(Short | Long, _nest("role", "abc", "bad"))
    assert len(calls) < LIMIT


def test_equal_values_at_other_places_get_their_own_answer():
    same = {"role": "longer", "child": None}
    assert _set(list[Short | Long], [same, dict(same), same])
    with pytest.raises(ValueError, match="^x.1.role "):
        _set(list[Short | Long], [same, {"role": "far too long", "child": None}])


def test_hints_of_a_typeddict_are_read_once(monkeypatch):
    class Row(TypedDict):
        text: str

    reads = []
    real = leaves.get_type_hints
    monkeypatch.setattr(leaves, "get_type_hints", lambda *a, **k: reads.append(a) or real(*a, **k))
    _set(list[Row], [{"text": "a"}] * 5)
    assert len(reads) == 1
