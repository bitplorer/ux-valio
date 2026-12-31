# SPDX-License-Identifier: MIT
"""``fill``: a dataclass from outside values, with every refused field told to a visitor."""

import datetime
import decimal
from dataclasses import dataclass, field
from enum import IntEnum
from typing import Annotated, NewType, NotRequired, Protocol, TypedDict, runtime_checkable

import pytest

from ux_valio import (
    BooleanValidator,
    DateValidator,
    DecimalValidator,
    EmailValidator,
    FieldError,
    FormErrors,
    IBANValidator,
    IntegerValidator,
    RequiredValidator,
    SlugValidator,
    StringValidator,
    URLValidator,
    Validator,
    fill,
    is_form,
    read_fields,
    read_rules,
)


@dataclass
class Joining:
    email: str = EmailValidator()
    password: str = StringValidator(min_length=8, max_length=64, message="Use 8 to 64 characters.")
    again: str = StringValidator()
    age: int = IntegerValidator(min_value=18, max_value=120)
    nick: str | None = StringValidator(max_length=10)
    news: bool = BooleanValidator(default=False)

    @email.post_validate
    def is_free(self, value: str) -> str:
        if value == "taken@example.com":
            raise FieldError("This address has an account.")
        return value

    @again.post_validate
    def same(self, value: str) -> str:
        if value != self.password:
            raise FieldError("The two passwords differ.")
        return value


GOOD = {"email": " Ada@Example.com ", "password": "analytical", "again": "analytical", "age": 36}


def refused(form, values):
    with pytest.raises(FormErrors) as caught:
        fill(form, values)
    return caught.value.fields


def test_a_filled_form_holds_checked_values():
    joining = fill(Joining, GOOD)
    assert joining == Joining("ada@example.com", "analytical", "analytical", 36, None, False)


def test_every_refused_field_is_told_without_its_value():
    values = {"email": "zz-mail", "password": "zz-pass", "again": "zz-other", "age": 3, "nick": "zz-long-nick", "evil": "zz"}
    with pytest.raises(FormErrors) as caught:
        fill(Joining, values)
    assert caught.value.fields == {
        "evil": "This form has no such field.",
        "email": "Enter an e-mail address like name@example.com.",
        "password": "Use 8 to 64 characters.",
        "age": "Enter a whole number from 18 to 120.",
        "nick": "Enter at most 10 characters.",
    }
    assert "zz" not in f"{caught.value!r} {caught.value.message}"
    assert set(caught.value.errors) == {"email", "password", "age", "nick"}


def test_a_hook_is_told_as_the_app_wrote_it():
    assert refused(Joining, GOOD | {"email": "taken@example.com"}) == {"email": "This address has an account."}
    assert refused(Joining, GOOD | {"again": "other"}) == {"again": "The two passwords differ."}


@pytest.mark.parametrize("given", [{}, {"age": None}])
def test_a_field_whose_type_has_no_none_needs_a_value(given):
    values = {k: v for k, v in GOOD.items() if k != "age"} | given
    assert refused(Joining, values) == {"age": "This field is required."}


def test_blank_text_is_no_value_where_none_is_allowed():
    assert fill(Joining, GOOD | {"nick": ""}).nick is None
    assert refused(Joining, GOOD | {"email": ""}) == {"email": "Enter an e-mail address like name@example.com."}


@pytest.mark.parametrize("value", ["36", 36.5, True, [36], {"a": 1}, 10**400])
def test_a_wrong_type_is_refused(value):
    assert refused(Joining, GOOD | {"age": value}) == {"age": "Enter a whole number from 18 to 120."}


class Size(IntEnum):
    SMALL = 1


class Seat(TypedDict):
    row: int
    free: NotRequired[bool]


type Count = int


@pytest.mark.parametrize("annotation, value", [
    (int, True),
    (int, False),
    (int | None, True),
    (Count, True),
    (NewType("Points", int), True),
    (int | str, True),
    (list[int], [1, True]),
    (list[int] | None, [True]),
    (tuple[int, ...], (True,)),
    (dict[str, int], {"a": True}),
    (dict[str, list[int]], {"a": [True]}),
    (Seat, {"row": True, "free": True}),
    (list[Seat], [{"row": 1}, {"row": True}]),
])
def test_true_is_no_whole_number(annotation, value):
    @dataclass
    class Form:
        value: annotation = Validator(debug=True)

    assert list(refused(Form, {"value": value})) == ["value"]
    assert Form(value).value == value  # in your own code Python's rule stays


@pytest.mark.parametrize("annotation, value", [
    (bool, True),
    (bool | int, True),
    (int | bool | None, False),
    (list[int | bool], [1, True]),
    (dict[str, bool], {"a": True}),
    (object, True),
    (Seat, {"row": 1, "free": True}),
    (int, 1),
    (int, Size.SMALL),
    (Size, Size.SMALL),
])
def test_true_stays_where_the_type_has_bool_and_a_number_stays_a_number(annotation, value):
    @dataclass
    class Form:
        value: annotation = Validator(debug=True)

    assert fill(Form, {"value": value}).value is value


def test_a_refused_true_reads_like_any_other_wrong_number():
    @dataclass
    class Form:
        count: int = IntegerValidator(min_value=1)
        told: int = IntegerValidator(message="How many?")

    assert refused(Form, {"count": True, "told": True}) == {"count": "Enter a whole number, 1 or more.", "told": "How many?"}


@pytest.mark.parametrize("value", [5, ["a"], {}, True])
@pytest.mark.parametrize("name", ["email", "password", "nick"])
def test_a_wrong_type_never_reaches_the_app_as_a_crash(name, value):
    assert list(refused(Joining, GOOD | {name: value})) == [name]


def test_the_text_of_another_error_is_for_the_log_and_without_the_value(caplog):
    @dataclass
    class Account:
        password: str = StringValidator()
        code: str = StringValidator()
        size: str = StringValidator(message="Pick a size.")

        @password.post_validate
        def strong(self, value: str) -> str:
            raise ValueError(f"{value} is in the list of known passwords")

        @code.post_validate
        def number(self, value: str) -> str:
            return str(int(value))

        @size.validator
        def known(self, value: str) -> None:
            {}[value]

        def __post_init__(self):
            raise ValueError(self.password)

    with pytest.raises(FormErrors) as caught:
        fill(Account, {"password": "zz-secret", "code": "zz-abc", "size": "zz-l"})
    assert caught.value.fields == {
        "password": "This value is not valid.", "code": "This value is not valid.", "size": "Pick a size.",
    }
    for told in ("Account.password", "Account.code", "Account.size", "KeyError", "ux_valio.FieldError", "str(int(value))"):
        assert told in caplog.text
    assert "zz" not in caplog.text and "zz" not in f"{caught.value!r}"


def test_an_error_in_post_init_is_not_shown_either(caplog):
    @dataclass
    class Pair:
        a: str = StringValidator()

        def __post_init__(self):
            int(self.a)

    with pytest.raises(FormErrors) as caught:
        fill(Pair, {"a": "zz"})
    assert (caught.value.fields, caught.value.message) == ({}, "Check the form.")
    assert "Pair.__post_init__" in caplog.text and "zz" not in caplog.text


def test_a_long_text_never_meets_the_pattern():
    @dataclass
    class Tag:
        name: str = StringValidator(pattern=r"^(\w+\s?)*$", max_length=20)

    assert refused(Tag, {"name": "a" * 100_000 + "!"}) == {"name": "This value is not valid."}

    @dataclass
    class Endless:
        name: str = StringValidator(max_length=20) & StringValidator(pattern="^a+$")

    class Row(TypedDict):
        rows: list[Row]
        name: Annotated[str, StringValidator(pattern="^a+$")]

    @dataclass
    class Rows:
        rows: list[Row] | None = Validator()

    for form in (Endless, Rows):
        with pytest.raises(TypeError, match="pattern without max_length"):
            read_fields(form)


class Row(TypedDict):
    code: Annotated[str, StringValidator(pattern="^a+$")]


class Bodied(TypedDict):
    code: str = StringValidator(pattern="^a+$")


class Child(Bodied):
    more: str


class Saving(TypedDict):
    code: str = StringValidator()

    @code.post_set
    def save(self, value): ...


type Code = Annotated[str, StringValidator(pattern="^a+$")]
type Alias = Row
Named = NewType("Named", Row)


class ByAlias(TypedDict):
    code: Code


@pytest.mark.parametrize("annotation", [
    Row, Bodied, Child, ByAlias, Alias, Named, list[Alias], dict[str, Row] | None, tuple[Row, ...], Saving,
])
def test_the_rules_inside_a_type_count_too(annotation):
    form = dataclass(type("One", (), {"__annotations__": {"x": annotation}, "x": Validator()}))
    with pytest.raises(TypeError, match="post_set" if annotation is Saving else "pattern without max_length"):
        read_fields(form)


def test_a_form_with_a_name_that_cannot_be_read_is_asked_again():
    class Waiting(TypedDict):
        x: "_Later"
        role: Annotated[str, StringValidator(max_length=4, debug=False)]

    form = dataclass(type("One", (), {"__annotations__": {"x": Waiting | str}, "x": Validator()}))
    with pytest.raises(NameError):
        fill(form, {"x": "s"})
    globals()["_Later"] = int
    try:
        with pytest.raises(TypeError, match="debug=False"):
            fill(form, {"x": "s"})
    finally:
        del globals()["_Later"]


@pytest.mark.parametrize("field_", [URLValidator(pattern="^zz+$"), SlugValidator(pattern="^zz+$")])
def test_a_named_text_with_a_pattern_needs_a_bound_too(field_):
    form = dataclass(type("One", (), {"__annotations__": {"x": str}, "x": field_}))
    with pytest.raises(TypeError, match="pattern without max_length"):
        read_fields(form)


def test_none_is_found_behind_an_alias():
    type Nick = str | None
    form = dataclass(type("One", (), {"__annotations__": {"x": Nick}, "x": Validator()}))
    assert fill(form, {}).x is None and fill(form, {"x": ""}).x is None


def test_a_box_that_must_be_checked():
    @dataclass
    class Terms:
        accepted: bool = BooleanValidator(in_choice=(True,), message="Accept the terms.")

    assert fill(Terms, {"accepted": True}).accepted is True
    assert refused(Terms, {"accepted": False}) == {"accepted": "Accept the terms."}


def test_a_hook_that_meets_another_type_refuses_it():
    @dataclass
    class Note:
        title: str = StringValidator()
        body: str = StringValidator()

        @title.pre_validate
        def strip(self, value: str) -> str:
            return value.strip()

    assert refused(Note, {"title": 5, "body": 5}) == {"title": "Enter some text.", "body": "Enter some text."}


def test_a_hook_that_reads_a_later_field_is_in_the_log(caplog):
    @dataclass
    class Turned:
        a: str = StringValidator()
        b: str = StringValidator()

        @a.post_validate
        def early(self, value: str) -> str:
            return self.b

    assert refused(Turned, {"a": "x", "b": 5}) == {"a": "This value is not valid.", "b": "Enter some text."}
    assert "AttributeError" in caplog.text and "return self.b" in caplog.text


@pytest.mark.parametrize("field_, text", [
    (StringValidator(min_length=1), "Enter some text."),
    (StringValidator(min_length=3), "Enter at least 3 characters."),
    (StringValidator(length=6), "Enter exactly 6 characters."),
    (StringValidator(pattern="^a$", max_length=9), "This value is not valid."),
    (StringValidator(in_choice=("a", "b")), "Choose one of the options."),
    (StringValidator(value="hunter2"), "This value is not valid."),
    (IBANValidator(), "This value is not valid."),
    (EmailValidator() & StringValidator(max_length=20), "Enter an e-mail address like name@example.com. Enter at most 20 characters."),
])
def test_the_sentence_says_the_rule(field_, text):
    form = dataclass(type("One", (), {"__annotations__": {"x": str}, "x": field_}))
    assert refused(form, {"x": ""}) == {"x": text}


@pytest.mark.parametrize("annotation, field_, text", [
    (int, IntegerValidator(min_value=1), "Enter a whole number, 1 or more."),
    (int, IntegerValidator(lt=9, multiple_of=2), "Enter a whole number, less than 9, in steps of 2."),
    (datetime.date, DateValidator(max_value=datetime.date(2026, 1, 1)), "Enter a date like 2026-12-30, 2026-01-01 or earlier."),
    (bool, BooleanValidator(), "Enter yes or no."),
    (int, IntegerValidator(message=lambda: "Bitte eine Zahl."), "Bitte eine Zahl."),
])
def test_the_sentence_of_other_types(annotation, field_, text):
    form = dataclass(type("One", (), {"__annotations__": {"x": annotation}, "x": field_}))
    assert refused(form, {"x": "nothing"}) == {"x": text}


def test_a_date_and_a_decimal_come_as_text():
    @dataclass
    class Bill:
        day: datetime.date = DateValidator()
        amount: decimal.Decimal = DecimalValidator(min_value=0)

    bill = fill(Bill, {"day": "2026-12-30", "amount": "1.50"})
    assert (bill.day, str(bill.amount)) == (datetime.date(2026, 12, 30), "1.50")
    assert set(refused(Bill, {"day": "2026-02-31", "amount": "sNaN"})) == {"day", "amount"}


def test_a_nested_object_is_a_typed_dict():
    class Address(TypedDict):
        city: str
        mail: Annotated[str, EmailValidator()]

    @dataclass
    class Order:
        address: Address = Validator(message="Check the address.")

    good = {"city": "Rome", "mail": "a@example.com"}
    assert fill(Order, {"address": good}).address["mail"] == "a@example.com"
    for bad in ({"city": "Rome"}, good | {"x": 1}, good | {"mail": "zz"}, "Rome"):
        assert refused(Order, {"address": bad}) == {"address": "Check the address."}


def test_post_init_checks_the_form_as_a_whole():
    @dataclass(frozen=True)
    class Stay:
        first: datetime.date = DateValidator()
        last: datetime.date = DateValidator()

        def __post_init__(self):
            if self.last < self.first:
                raise FieldError("The stay ends before it starts.")

    assert fill(Stay, {"first": "2026-01-01", "last": "2026-01-02"}).last.day == 2
    with pytest.raises(FormErrors) as caught:
        fill(Stay, {"first": "2026-01-02", "last": "2026-01-01"})
    assert (caught.value.fields, caught.value.message) == ({}, "The stay ends before it starts.")


def test_two_visitors_share_nothing():
    first, second = fill(Joining, GOOD), fill(Joining, GOOD | {"age": 40})
    refused(Joining, GOOD | {"age": 1})
    assert (first.age, second.age) == (36, 40)
    assert not Joining.__dict__["age"].errors


def test_a_form_that_cannot_come_from_outside():
    @runtime_checkable
    class Store(Protocol):
        def save(self) -> None: ...

    @dataclass
    class Plain:
        x: str = StringValidator()
        store: list = field(default_factory=list)

    @dataclass
    class Saves:
        x: str = StringValidator()

        @x.post_set
        def save(self, value: str) -> None: ...

    @dataclass
    class Sends:
        x: str = StringValidator() & StringValidator()

        @x.task_post_set
        def send(self, value: str) -> None: ...

    @dataclass
    class Quiet:
        x: str = StringValidator(debug=False)

    for form, why in ((Plain, "no validator"), (Saves, "save after fill"), (Sends, "save after fill"), (Quiet, "debug=False")):
        assert is_form(form)
        with pytest.raises(TypeError, match=why):
            read_fields(form)
    assert not is_form(Store) and not is_form(dict)
    with pytest.raises(TypeError, match="no dataclass"):
        fill(dict, {})


def test_the_fields_and_their_types():
    assert read_fields(Joining) == {"email": str, "password": str, "again": str, "age": int, "nick": str | None, "news": bool}


def test_the_rules_that_are_set():
    assert read_rules(Joining) == {
        "email": {},
        "password": {"required": True, "min_length": 8, "max_length": 64},
        "again": {},  # an empty text passes
        "age": {"required": True, "min_value": 18, "max_value": 120},
        "nick": {"max_length": 10},
        "news": {},
    }


def test_the_rules_of_a_composition_are_the_strictest_that_always_hold():
    @dataclass
    class Mixed:
        both: str = StringValidator(min_length=2, max_length=9) & StringValidator(min_length=0, max_length=5)
        one: str = StringValidator(max_length=3) | StringValidator(min_length=8)
        zero: int = IntegerValidator(min_value=0, default=1)
        asked: str | None = RequiredValidator(True) & StringValidator()

    assert read_rules(Mixed) == {
        "both": {"required": True, "min_length": 2, "max_length": 5},
        "one": {},
        "zero": {"min_value": 0},
        "asked": {},  # a hook may still give the value
    }


@pytest.mark.parametrize("field", [
    lambda **more: StringValidator(required=True, max_length=9, **more),
    lambda **more: RequiredValidator(True, **more) & StringValidator(max_length=9),
])
def test_a_required_text_refuses_the_empty_text_as_the_browser_does(field):
    @dataclass
    class Named:
        name: str = field()

        @name.pre_validate
        def strip(self, value: str) -> str:
            return value[1:] if value == "-" else value

    @dataclass
    class Told:
        name: str = field(message="Tell us your name.")

    assert read_rules(Named) == {"name": {"required": True, "max_length": 9}}
    assert [refused(Named, {"name": empty}) for empty in ("", "-", None)] == [{"name": "This field is required."}] * 3
    assert refused(Told, {"name": ""}) == {"name": "Tell us your name."}
    assert fill(Named, {"name": " "}).name == " "
    with pytest.raises(ValueError, match="name requires value, got ''"):
        Named("")


def test_the_rules_of_what_fill_does_not_take_are_refused():
    with pytest.raises(TypeError, match="no dataclass"):
        read_rules(dict)


def test_message_is_kept_by_a_composition():
    assert (StringValidator(message="A.") & StringValidator(max_length=3)).message == "A."
    with pytest.raises(TypeError, match="conflicting message"):
        StringValidator(message="A.") & StringValidator(message="B.")
