# SPDX-License-Identifier: MIT
"""A key rule that could not run is refused when the class is defined."""

import collections
from collections.abc import Callable, Container, Iterable, Iterator, Reversible
from typing import Annotated, Any, Literal, NamedTuple, TypedDict

import pytest

from ux_valio import StringValidator, Validator


class Row(TypedDict):
    role: str = StringValidator(max_length=4)


class Pair(NamedTuple):
    row: Row


class Point(NamedTuple):
    x: int
    next: "Point | None" = None


class InRow(TypedDict):
    rows: collections.deque[Row]


class Rules(TypedDict):
    tags: collections.deque[Annotated[str, StringValidator(max_length=4)]]


class Rows(list[int]):
    pass


type Nested = list[Nested] | Row
type Deep = collections.deque[Deep] | int


def _bind(annotation):
    return type("Owner", (), {"__annotations__": {"x": annotation}, "x": Validator()})()


@pytest.mark.parametrize(
    "annotation",
    [
        collections.deque[Row],
        collections.OrderedDict[str, Row],
        collections.defaultdict[str, list[Row]],
        collections.ChainMap[str, Row],
        Iterable[Row],
        Iterator[Row],
        Reversible[Row],
        Container[Row],
        list[collections.deque[Row] | None],
        Pair,
        list[Pair],
        InRow,
        dict[str, InRow],
        Rules,
    ],
)
def test_a_rule_that_cannot_run_is_refused_at_bind(annotation):
    with pytest.raises(TypeError, match="use a list, tuple or dict"):
        _bind(annotation)


@pytest.mark.parametrize(
    "annotation",
    [
        Any, Row, list[Row], tuple[Row, int], dict[str, Row | None], Nested, Deep, Rows, Point,
        collections.deque[int], Iterable[str], Callable[[Row], Row], type[int], Literal["a"], str,
    ],
)
def test_other_types_bind(annotation):
    _bind(annotation)


def test_a_name_that_is_defined_later_is_refused_at_the_first_value():
    class Late(TypedDict):
        rows: "collections.deque[_Later]"

    box = _bind(Late)
    globals()["_Later"] = Row
    try:
        with pytest.raises(TypeError):
            box.x = {"rows": collections.deque()}
    finally:
        del globals()["_Later"]
