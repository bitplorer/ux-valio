# SPDX-License-Identifier: MIT
"""A rule inside a type runs, or the class definition refuses it. It is never skipped."""

import collections
import itertools
import sys
import types
from collections.abc import AsyncIterator, Callable, Container, Iterable, Mapping, Sequence
from typing import (
    Annotated, Any, Generic, Literal, NamedTuple, NewType, Protocol, TypeAliasType, TypedDict, TypeVar, runtime_checkable,
)

import pytest

from ux_valio import IntegerValidator, RequiredValidator, StringValidator, Validator
from ux_valio.validators.facade import ValidationPath

Short = Annotated[str, StringValidator(max_length=4)]


class Row(TypedDict):
    role: str = StringValidator(max_length=4)


class Plain(TypedDict):
    role: str


class Point(NamedTuple):
    x: int
    next: "Point | None" = None


class Rows(list[int]):
    pass


class Tree(list["Tree"]):
    pass


class Repo[T]:
    pass


class Users(Repo[Row]):
    pass


class Page[T](Repo[T], list[T]):
    pass


class Item[T: Mapping](TypedDict):
    item: T


class RowItem(Item[Row]):
    pass


class Text[T: str](TypedDict):
    text: T


class ShortText(Text[Short]):
    more: int


class Bounded[T: Row](TypedDict):
    row: T


@runtime_checkable
class Sized[T](Protocol):
    def __len__(self) -> int: ...


class RowsAndStore(Repo[Row], list[Row]):
    pass


class Untyped(Validator):
    validation_path = ValidationPath((RequiredValidator._validate_required,))


class Pair[T](NamedTuple):
    item: T


type Nested = list[Nested] | Row
type Listed[T] = list[T]
type Deep = collections.deque[Deep] | int


def _bind(annotation, validator=None):
    field = Validator() if validator is None else validator
    return type("Owner", (), {"__annotations__": {"x": annotation}, "x": field})()


def _named_tuple(inner):
    return NamedTuple("Named", [("item", inner)])


def _typed_dict(inner):
    return TypedDict("Outer", {"item": inner})


def _subclass(inner):
    return type("Items", (list,), {"__orig_bases__": (list[inner],)})


def _type_var(inner):
    return TypeVar("T", bound=inner)


# name: type around a type, value around a value, whether its rules run
SHAPES = {
    "alias": (lambda t: TypeAliasType("Alias", t), lambda v: v, True),
    "dict": (lambda t: dict[str, t], lambda v: {"a": v}, True),
    "list": (lambda t: list[t], lambda v: [v], True),
    "mapping": (lambda t: Mapping[str, t], lambda v: {"a": v}, True),
    "new type": (lambda t: NewType("New", t), lambda v: v, True),
    "optional": (lambda t: t | None, lambda v: v, True),
    "sequence": (lambda t: Sequence[t], lambda v: [v], True),
    "tuple": (lambda t: tuple[int, t], lambda v: (1, v), True),
    "tuple of any length": (lambda t: tuple[t, ...], lambda v: (v,), True),
    "type variable": (_type_var, lambda v: v, True),
    "typed dict": (_typed_dict, lambda v: {"item": v}, True),
    "deque": (lambda t: collections.deque[t], lambda v: collections.deque([v]), False),
    "iterable": (lambda t: Iterable[t], lambda v: [v], False),
    "named tuple": (_named_tuple, lambda v: (v,), False),
    "ordered dict": (lambda t: collections.OrderedDict[str, t], lambda v: collections.OrderedDict(a=v), False),
    "subclass": (_subclass, lambda v: [v], False),
}


NESTED = [names for depth in range(3) for names in itertools.product(SHAPES, repeat=depth)]


@pytest.mark.parametrize("names", NESTED, ids="-".join)
def test_a_rule_runs_or_is_refused_at_bind(names):
    for annotation, good, bad in ((Short, "ok", "too long"), (Row, {"role": "ok"}, {"role": "too long"})):
        for name in names:
            annotation, good, bad = SHAPES[name][0](annotation), SHAPES[name][1](good), SHAPES[name][1](bad)
        if not all(SHAPES[name][2] for name in names):
            with pytest.raises(TypeError, match="would not run"):
                _bind(annotation)
            continue
        box = _bind(annotation)
        box.x = good
        assert box.x == good
        with pytest.raises(ValueError, match="maximum length 4"):
            box.x = bad


@pytest.mark.parametrize(
    "annotation",
    [
        AsyncIterator[Row], Container[Row], Page[Row], Item[Row], Pair[Row], Listed[Row],
        RowItem, ShortText, list[ShortText], collections.deque[ShortText], RowsAndStore, Sized[Row],
        collections.ChainMap[str, Row], list[collections.deque["Row"]],
        Repo[Short], Repo[list[Short]], list[Repo[Short]], collections.deque[Users | Row],
        Annotated[Any, Validator[collections.deque[Row]]()],
    ],
)
def test_other_places_are_refused_at_bind(annotation):
    with pytest.raises(TypeError, match="would not run"):
        _bind(annotation)


@pytest.mark.parametrize(
    "annotation",
    [
        Any, Nested, Deep, Rows, Tree, Point, Plain, Sized[int], Repo[int], collections.deque[Plain], Iterable[str],
        Callable[[Row], Row], type[Row], type[int], Literal["a"], str, Generic,
    ],
)
def test_types_without_a_lost_rule_bind(annotation):
    _bind(annotation)


@pytest.mark.parametrize("annotation", [Repo[Row], Users, Users | None, list[Users], collections.deque[Repo[Row]]])
def test_a_class_that_is_no_collection_is_opaque(annotation):
    _bind(annotation)
    box = _bind(Users)
    box.x = users = Users()
    assert box.x is users
    with pytest.raises(TypeError):
        box.x = {"role": "ok"}


def test_a_type_parameter_whose_bound_names_itself():
    def of[T: list[T]](): ...

    box = _bind(of.__type_params__[0])
    box.x = [[]]
    assert box.x == [[]]


@pytest.mark.parametrize(
    "annotation, validator",
    [
        (Row, lambda: Validator[dict]()),
        (Row, lambda: RequiredValidator()),
        (Row, lambda: Untyped()),
        (Row, lambda: Validator[dict]() | Validator[list]()),
        (None, lambda: Validator[collections.deque[Row]]() & Validator()),
        (None, lambda: Validator[Iterable[Row]]() | IntegerValidator()),
    ],
)
def test_a_validator_that_does_not_run_the_rules_is_refused(annotation, validator):
    with pytest.raises(TypeError, match="not run"):
        _bind(annotation, validator())


def test_the_bound_of_a_type_parameter_runs_its_rules():
    box = _bind(Bounded)
    box.x = {"row": {"role": "ok"}}
    with pytest.raises(ValueError):
        box.x = {"row": {"role": "too long"}}


def test_a_key_runs_the_rules_of_its_type_with_any_validator():
    class Outer(TypedDict):
        row: Row = RequiredValidator()

    box = _bind(Outer)
    box.x = {"row": {"role": "ok"}}
    with pytest.raises(ValueError):
        box.x = {"row": {"role": "too long"}}


@pytest.mark.parametrize("validator", [lambda: Validator[Row]() | Validator[int](), lambda: Validator() & RequiredValidator()])
def test_a_composed_validator_runs_the_rules(validator):
    box = _bind(Row, validator())
    box.x = {"role": "ok"}
    with pytest.raises(ValueError):
        box.x = {"role": "too long"}


SHOP = """
import typing
from typing import Annotated, NamedTuple, NotRequired, TypedDict, TYPE_CHECKING
from ux_valio import StringValidator
if TYPE_CHECKING:
    from nowhere import Hidden
class Repo[T]: pass
class Users(Repo["User"]): pass
class Kids(Repo[list["User"]]): pass
class Tree(list["Tree"]): pass
class Trees(tuple["Trees", ...]): pass
class Bound[K: "User"](Repo[K]): pass
class HiddenRepo(Repo["Hidden"]): pass
class HiddenList(list["Hidden"]): pass
class HiddenField(NamedTuple):
    x: "Hidden"
    y: int
class Node[T](Repo["Node[T]"]): pass
class Nodes[T](list["Nodes[T]"]): pass
type Quoted = list["User"] | dict[str, "Tree"]
class User: pass
class Row(TypedDict):
    role: str = StringValidator(max_length=4)
class Rows(list["Row"]): pass
class RuleRepo(Repo["Annotated[str, StringValidator(max_length=4)]"]): pass
type RowAlias = frozenset[Rows]
class HiddenAndRule(NamedTuple):
    x: "Hidden"
    row: Row
class HiddenKey(TypedDict):
    x: NotRequired["Hidden"]
    y: "typing.NotThere"
    role: str = StringValidator(max_length=4)
class Text[T: str](TypedDict):
    text: T
class ShortText(Text["Short"]):
    more: int
Short = Annotated[str, StringValidator(max_length=4)]
"""


@pytest.fixture
def shop(monkeypatch):
    module = types.ModuleType("valio_test_shop")
    monkeypatch.setitem(sys.modules, module.__name__, module)
    exec(SHOP, vars(module))
    return module


def test_a_quoted_name_is_read_in_its_own_module(shop):
    for annotation in (shop.Users, shop.Users | None, list[shop.Users], shop.Kids, shop.Bound, shop.Bound[shop.User],
                       shop.HiddenRepo, shop.Node, shop.Node[int]):
        box = _bind(annotation)
        with pytest.raises(TypeError, match="expect"):
            box.x = 1
    for cls in (shop.Users, shop.Kids, shop.Tree, shop.Trees, shop.HiddenRepo, shop.Node, shop.Nodes):
        box = _bind(cls)
        box.x = value = cls()
        assert box.x is value
    _bind(shop.Quoted)
    for annotation in (shop.Rows, shop.RuleRepo, shop.RowAlias, Repo[shop.RuleRepo], shop.ShortText,
                       list[shop.ShortText], collections.deque[shop.ShortText]):
        with pytest.raises(TypeError, match="^Owner.x: a rule .* would not run"):
            _bind(annotation)


def test_a_name_that_can_never_be_read_does_not_stop_an_assignment(shop):
    for annotation, value in (
        (shop.HiddenList, shop.HiddenList([1])),
        (shop.HiddenField, shop.HiddenField(1, 2)),
        (list[shop.HiddenField], [shop.HiddenField(1, 2)]),
    ):
        box = _bind(annotation)
        for _ in range(2):
            box.x = value
            assert box.x is value


def test_a_name_that_can_never_be_read_next_to_a_rule_stops_the_assignment(shop):
    row = {"y": 1, "role": "ok"}
    for annotation, value in (
        (shop.HiddenAndRule, shop.HiddenAndRule(1, {"role": "ok"})),
        (collections.deque[shop.HiddenKey], collections.deque([row])),
        (Iterable[shop.HiddenKey], [row]),
        (_named_tuple(shop.HiddenKey), (row,)),
        (list[shop.HiddenKey], [row]),
    ):
        box = _bind(annotation)
        for _ in range(2):
            with pytest.raises(NameError, match="^Owner.x: .*(Hidden|NotThere)"):
                box.x = value


def test_a_later_name_in_the_type_of_a_validator_in_the_type():
    class Later(TypedDict):
        row: "_Later"

    boxes = [_bind(Annotated[Any, Validator[inner]()]) for inner in (Later, collections.deque[Later])]
    for box in boxes:
        with pytest.raises(NameError, match="^Owner.x: .*_Later"):
            box.x = {}
    globals()["_Later"] = Row
    try:
        boxes[0].x = {"row": {"role": "ok"}}
        with pytest.raises(ValueError, match="maximum length 4"):
            boxes[0].x = {"row": {"role": "too long"}}
        with pytest.raises(TypeError, match="would not run"):
            boxes[1].x = collections.deque()
    finally:
        del globals()["_Later"]


def test_a_name_that_is_defined_later_is_read_with_the_first_value():
    class InDict(TypedDict):
        rows: "collections.deque[_Later]"

    class InTuple(NamedTuple):
        row: "_Later"

    type InAlias = collections.deque[_Later]
    boxes = [_bind(annotation) for annotation in (InDict, InTuple, InAlias, list[InTuple])]
    with pytest.raises(NameError):
        boxes[2].x = collections.deque()
    globals()["_Later"] = Row
    try:
        for box in boxes:
            for _ in range(2):
                with pytest.raises(TypeError, match="would not run"):
                    box.x = collections.deque()
    finally:
        del globals()["_Later"]


def test_a_rule_on_the_field_itself_cannot_change_the_value():
    class Lower(StringValidator):
        def _pre_validate(self, instance, value):
            return value.lower()

    box = _bind(Annotated[str, Lower()])
    box.x = "ok"
    with pytest.raises(TypeError, match="make it the default of the field"):
        box.x = "OK"
    box = _bind(list[Annotated[str, Lower()]])
    box.x = ["OK"]
    assert box.x == ["ok"]
