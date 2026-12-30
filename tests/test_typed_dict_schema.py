# SPDX-License-Identifier: MIT
"""TypedDict is the schema. No BaseModel / Schema twin. field-default hangs on keys."""

import inspect
from dataclasses import dataclass
from typing import Annotated, Mapping, Optional, Sequence, TypedDict

import pytest

from ux_valio import EmailValidator, StringValidator, ValidationErrors, Validator
from ux_valio.validators import base as base_mod
from ux_valio.validators.leaves import _validate_typed_dict


class Movie(TypedDict):
    title: str
    year: int


class Person(TypedDict):
    name: Annotated[str, StringValidator(min_length=2)]
    email: Annotated[str, EmailValidator()]
    age: int


@dataclass
class Catalog:
    movie: Movie = Validator()


@dataclass
class Signup:
    person: Person = Validator()


def test_typeddict_field_accepts_matching_mapping():
    assert Catalog(movie={"title": "Heat", "year": 1995}).movie["year"] == 1995


def test_typeddict_missing_required_key_is_type_error():
    with pytest.raises(TypeError):
        Catalog(movie={"title": "Heat"})


def test_typeddict_wrong_value_type_is_type_error():
    with pytest.raises(TypeError):
        Catalog(movie={"title": "Heat", "year": "1995"})


def test_typeddict_extra_key_is_rejected():
    with pytest.raises(TypeError):
        Catalog(movie={"title": "Heat", "year": 1995, "extra": 1})


def test_annotated_min_length_runs_on_typeddict_key():
    with pytest.raises(ValueError, match="person.name"):
        Signup(person={"name": "A", "email": "ada@example.com", "age": 30})


def test_annotated_email_runs_on_typeddict_key():
    with pytest.raises(ValueError, match="email"):
        Signup(person={"name": "Ada", "email": "not-an-email", "age": 30})


def test_annotated_typeddict_accepts_valid_person():
    got = Signup(
        person={"name": "Ada", "email": "ada@example.com", "age": 30}
    ).person
    assert got["email"] == "ada@example.com"


def test_notrequired_key_may_be_omitted():
    import sys

    if sys.version_info < (3, 11):
        pytest.skip("NotRequired is typing 3.11+")
    from typing import NotRequired

    class OptionalNick(TypedDict):
        name: str
        nick: NotRequired[str]

    @dataclass
    class Box:
        row: OptionalNick = Validator()

    assert OptionalNick.__required_keys__ == frozenset({"name"})
    assert OptionalNick.__optional_keys__ == frozenset({"nick"})
    assert "nick" not in Box(row={"name": "Ada"}).row
    assert Box(row={"name": "Ada", "nick": "A"}).row["nick"] == "A"
    with pytest.raises(TypeError):
        Box(row={"nick": "A"})
    with pytest.raises(TypeError):
        Box(row={"name": "Ada", "nick": 1})


def test_total_false_keys_are_all_optional():
    class Open(TypedDict, total=False):
        title: str
        year: int

    @dataclass
    class Box:
        row: Open = Validator()

    assert Open.__required_keys__ == frozenset()
    assert Box(row={}).row == {}
    assert Box(row={"title": "Heat"}).row["title"] == "Heat"
    with pytest.raises(TypeError):
        Box(row={"title": 1})
    with pytest.raises(TypeError):
        Box(row={"title": "Heat", "extra": 1})


def test_required_overrides_total_false():
    import sys

    if sys.version_info < (3, 11):
        pytest.skip("Required is typing 3.11+")
    from typing import Required

    class Patch(TypedDict, total=False):
        title: Required[str]
        year: int

    @dataclass
    class Box:
        row: Patch = Validator()

    assert Patch.__required_keys__ == frozenset({"title"})
    assert Patch.__optional_keys__ == frozenset({"year"})
    with pytest.raises(TypeError):
        Box(row={})
    with pytest.raises(TypeError):
        Box(row={"year": 1995})
    assert Box(row={"title": "Heat"}).row["title"] == "Heat"
    assert Box(row={"title": "Heat", "year": 1995}).row["year"] == 1995


def test_notrequired_annotated_skips_extras_when_omitted():
    import sys

    if sys.version_info < (3, 11):
        pytest.skip("NotRequired is typing 3.11+")
    from typing import NotRequired

    class Contact(TypedDict):
        name: str
        email: NotRequired[Annotated[str, EmailValidator()]]

    @dataclass
    class Box:
        row: Contact = Validator()

    assert Box(row={"name": "Ada"}).row == {"name": "Ada"}
    assert Box(row={"name": "Ada", "email": "ada@example.com"}).row["email"] == (
        "ada@example.com"
    )
    with pytest.raises(ValueError):
        Box(row={"name": "Ada", "email": "not-an-email"})


def test_annotated_notrequired_wrapping_is_the_same_door():
    import sys

    if sys.version_info < (3, 11):
        pytest.skip("NotRequired is typing 3.11+")
    from typing import NotRequired

    class Contact(TypedDict):
        name: str
        email: Annotated[NotRequired[str], EmailValidator()]

    @dataclass
    class Box:
        row: Contact = Validator()

    assert "email" not in Box(row={"name": "Ada"}).row
    with pytest.raises(ValueError):
        Box(row={"name": "Ada", "email": "not-an-email"})


def test_required_annotated_still_requires_the_key():
    import sys

    if sys.version_info < (3, 11):
        pytest.skip("Required is typing 3.11+")
    from typing import Required

    class Form(TypedDict, total=False):
        name: Required[Annotated[str, StringValidator(min_length=2)]]

    @dataclass
    class Box:
        row: Form = Validator()

    with pytest.raises(TypeError):
        Box(row={})
    with pytest.raises(ValueError, match="name"):
        Box(row={"name": "A"})
    assert Box(row={"name": "Ada"}).row["name"] == "Ada"


def test_typeddict_child_keeps_parent_required_keys():
    class Base(TypedDict):
        name: str

    class Child(Base, total=False):
        age: int

    @dataclass
    class Box:
        row: Child = Validator()

    with pytest.raises(TypeError):
        Box(row={})
    assert Box(row={"name": "Ada"}).row["name"] == "Ada"
    assert Box(row={"name": "Ada", "age": 1}).row["age"] == 1


def test_typeddict_pre_validate():
    class Profile(TypedDict):
        name: str = StringValidator()

        @name.pre_validate
        def strip_name(self, value):
            return value.strip()

    @dataclass
    class Box:
        person: Profile = Validator()

    built = Profile()
    assert not isinstance(built.get("name"), StringValidator)
    assert Box(person={"name": "  Ada  "}).person["name"] == "Ada"


def test_typed_dict_checker_is_cached_across_validate():
    """The walker is bound once. A later type check does not import it again."""
    assert "import " not in inspect.getsource(base_mod.ValidateProperty._validate_type)
    assert base_mod._validate_typed_dict_fn is _validate_typed_dict

    previous = base_mod._validate_typed_dict_fn
    calls: list[object] = []

    def _counting(owner, value, annotation=None, instance=None):
        calls.append(value)
        return _validate_typed_dict(owner, value, annotation, instance)

    base_mod._validate_typed_dict_fn = _counting
    try:
        assert Catalog(movie={"title": "Heat", "year": 1995}).movie["title"] == "Heat"
        with pytest.raises(ValueError, match="person.name"):
            Signup(person={"name": "A", "email": "ada@example.com", "age": 30})
        assert len(calls) == 2
        assert base_mod._validate_typed_dict_fn is _counting
    finally:
        base_mod._validate_typed_dict_fn = previous


def test_unbound_typed_dict_checker_loads_once_and_still_validates():
    previous = base_mod._validate_typed_dict_fn
    base_mod._validate_typed_dict_fn = None
    try:
        assert Catalog(movie={"title": "Heat", "year": 1995}).movie["year"] == 1995
        loaded = base_mod._validate_typed_dict_fn
        assert loaded is _validate_typed_dict
        with pytest.raises(TypeError):
            Catalog(movie={"year": 1995})
        assert Catalog(movie={"title": "Ali", "year": 2001}).movie["year"] == 2001
        assert base_mod._validate_typed_dict_fn is loaded
    finally:
        base_mod._validate_typed_dict_fn = previous


def test_typeddict_validator():
    class Profile(TypedDict):
        name: str = StringValidator()

        @name.validator
        def no_digit(self, value):
            if any(char.isdigit() for char in value):
                raise ValueError("name must not contain digits")

    @dataclass
    class Box:
        person: Profile = Validator()

    assert Box(person={"name": "Ada"}).person["name"] == "Ada"
    with pytest.raises(ValueError, match="digits"):
        Box(person={"name": "Ada1"})


class Member(TypedDict):
    role: str = StringValidator(max_length=4)
    mail: Annotated[str, StringValidator(max_length=4)] | None

    @role.pre_validate
    def strip_role(self, value):
        return value.strip()


class Lead(Member):
    level: int


class Team(TypedDict):
    members: list[Member]
    tags: list[Annotated[str, StringValidator(max_length=4)]]


class Named(TypedDict):
    role: str = StringValidator(max_length=9)
    mail: str | None

    @role.pre_validate
    def upper_role(self, value):
        return value.upper()


type Members = list[Member]


def _bind(annotation, **kwargs):
    owner = type("Owner", (), {"__annotations__": {"x": annotation}, "x": Validator(**kwargs)})
    return owner()


def _member(role=" boss ", mail=None):
    return {"role": role, "mail": mail}


@pytest.mark.parametrize(
    "annotation, wrap, label",
    [
        (Member, lambda m: m, "x.role"),
        (Member | None, lambda m: m, "x.role"),
        (Optional[Member], lambda m: m, "x.role"),
        (int | list[Member], lambda m: [m], "x.0.role"),
        (list[Member], lambda m: [_member(), m], "x.1.role"),
        (Sequence[Member | None], lambda m: [None, m], "x.1.role"),
        (dict[str, Member], lambda m: {"a": m}, "x.a.role"),
        (Mapping[str, list[Member]], lambda m: {"a": [m]}, "x.a.0.role"),
        (tuple[int, Member], lambda m: (1, m), "x.1.role"),
        (tuple[Member, ...], lambda m: (m,), "x.0.role"),
        (Members, lambda m: [m], "x.0.role"),
        (Annotated[list[Member], "note"], lambda m: [m], "x.0.role"),
        (Team, lambda m: {"members": [m], "tags": []}, "x.members.0.role"),
        (Lead, lambda m: {**m, "level": 1}, "x.role"),
    ],
)
def test_key_rules_run_wherever_the_type_holds_a_typeddict(annotation, wrap, label):
    box = _bind(annotation)
    box.x = wrap(_member())
    assert "' boss '" not in str(box.x) and "'boss'" in str(box.x)
    with pytest.raises(ValueError, match=f"^{label} "):
        box.x = wrap(_member(role="too long"))


def test_a_rule_inside_the_type_of_a_key_runs():
    with pytest.raises(ValueError, match="^x.mail "):
        _bind(Member).x = _member(mail="too long")
    with pytest.raises(ValueError, match="^x.tags.1 "):
        _bind(Team).x = {"members": [], "tags": ["ok", "too long"]}


def test_a_union_takes_the_member_whose_rules_accept_the_value():
    box = _bind(Member | Named)
    box.x = _member(role=" six ")
    assert box.x["role"] == "six"
    box.x = _member(role=" sixsix ")
    assert box.x["role"] == " SIXSIX "
    with pytest.raises(ValueError):
        box.x = _member(role="longer than nine")


def test_all_failures_in_a_list_are_collected():
    with pytest.raises(ValidationErrors) as caught:
        _bind(list[Member]).x = [_member(role="too long"), _member(), _member(role="too long")]
    assert [str(err).split()[0] for err in caught.value.errors] == ["x.0.role", "x.2.role"]


def test_a_check_leaves_the_name_of_the_shared_validator_alone():
    seen = []

    class Row(TypedDict):
        role: str = StringValidator()

        @role.validator
        def see(self, value):
            seen.append(Row.__dict__["role"].name)

    _bind(Row).x = {"role": "a"}
    assert seen == ["role"]
