# SPDX-License-Identifier: MIT
"""A nested value is checked once per question."""

from typing import Annotated, TypedDict

import pytest

from ux_valio import IntegerValidator, StringValidator, Validator
from ux_valio.validators import leaves

DEPTH = 12
LIMIT = 200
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


class TypedShort(TypedDict):
    text: Text
    role: str = StringValidator(max_length=4)
    child: "TypedShort | TypedLong | None"


class TypedLong(TypedDict):
    text: Text
    role: str = StringValidator(max_length=9)
    child: "TypedShort | TypedLong | None"


class BelowTop(IntegerValidator):
    def validate(self, instance=None, value=None):
        super().validate(instance, value)
        if value > instance["top"]:
            raise ValueError("over top")


type Price = Annotated[int, BelowTop()] | Annotated[str, StringValidator()]


class Halved(TypedDict):
    top: int = IntegerValidator()
    price: Price

    @top.pre_validate
    def halve(self, value):
        return value // 2


class Whole(TypedDict):
    top: int = IntegerValidator()
    price: Price


class Kind(Validator):
    def __init__(self, kind):
        super().__init__()
        self.kind = kind

    def validate(self, instance=None, value=None):
        calls.append(value)
        if value["kind"] != self.kind:
            raise ValueError("another kind")


class Cat(TypedDict):
    kind: str = StringValidator(max_length=4)
    child: "Annotated[Cat, Kind('cat')] | Annotated[Dog, Kind('dog')] | None"


class Dog(TypedDict):
    kind: str = StringValidator(max_length=4)
    child: "Annotated[Cat, Kind('cat')] | Annotated[Dog, Kind('dog')] | None"


class ShortRow(TypedDict):
    role: str = StringValidator(max_length=4)
    rows: "list[ShortRow] | list[LongRow]"

    @role.pre_validate
    def strip(self, value):
        _count(value)
        return value.strip()


class LongRow(TypedDict):
    role: str = StringValidator(max_length=9)
    rows: "list[ShortRow] | list[LongRow]"

    @role.pre_validate
    def strip(self, value):
        _count(value)
        return value.strip()


def _nest(key, outer, last, depth=DEPTH, **more):
    value = {key: last, "child": None, **more}
    for _ in range(depth):
        value = {key: outer, "child": value, **more}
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


def test_types_inside_a_rule_check_are_not_asked_at_every_level():
    counts = []
    for depth in (DEPTH, 2 * DEPTH):
        assert _set(TypedShort | TypedLong, _nest("role", "longer", "longer", depth, text="good"))
        counts.append(len(calls))
        assert len(calls) < 1000
    assert counts[1] < 5 * counts[0]


def test_members_that_have_a_rule_of_their_own():
    for depth in (DEPTH, 2 * DEPTH):
        assert _set(Cat | Dog, _nest("kind", "dog", "dog", depth))
        assert len(calls) < 10 * depth


def test_a_value_accepted_before_a_roll_back_keeps_what_its_rules_wrote():
    for depth in (DEPTH, 2 * DEPTH):
        value = {"role": " ok ", "rows": []}
        for _ in range(depth):
            value = {"role": " ok ", "rows": [value, {"role": "longer", "rows": []}]}
        stored = _set(ShortRow | LongRow, value)
        assert len(calls) < 10 * depth
        while stored["rows"]:
            assert stored["role"] == "ok"
            stored = stored["rows"][0]
        assert stored["role"] == "ok"


def test_a_rule_that_reads_its_mapping_is_asked_for_each_member():
    value = {"top": 10, "price": 8}
    assert _set(Halved | Whole, value) == {"top": 10, "price": 8}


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
