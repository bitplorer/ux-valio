# SPDX-License-Identifier: MIT
"""Fill a dataclass with values from outside: every field is checked, every refusal is told.

``Joining(email=..., age=...)`` raises at the first refused field, for a
programmer. ``fill(Joining, values)`` goes on, and tells a visitor.
"""

from __future__ import annotations

import datetime
import decimal
from dataclasses import fields, is_dataclass
from typing import Any, Mapping, TypeVar, get_args

from ux_valio.errors import ValidationErrors
from ux_valio.validators.base import AllOf, ValidateProperty, _annotation_accepts
from ux_valio.validators.facade import Validator

T = TypeVar("T")

MISSING = "This field is required."
NOT_VALID = "This value is not valid."
# What a refused value raises. Anything else is a bug and passes through.
_REFUSED = (ValueError, TypeError, ArithmeticError, FileNotFoundError)


class FormErrors(ValueError):
    """The refused fields: ``fields`` is name to sentence, without the values.

    ``message`` is about the form as a whole. ``errors`` has the raised
    errors for a log; their texts do hold the values.
    """

    def __init__(
        self,
        fields: Mapping[str, str],
        message: str = "Check the marked fields.",
        errors: Mapping[str, Exception] | None = None,
    ) -> None:
        super().__init__(message)  # not the names: a visitor can send any
        self.fields = dict(fields)
        self.message = message
        self.errors = dict(errors or {})


def is_form(form: Any) -> bool:
    """A dataclass with a validator on at least one field."""
    return (
        isinstance(form, type)
        and is_dataclass(form)
        and any(isinstance(f.default, ValidateProperty) for f in fields(form))
    )


def read_fields(form: type) -> dict[str, Any]:
    """Name and type of each field that ``fill`` takes.

    ``TypeError`` for a form that cannot come from outside: a field
    without a validator, or with a hook that saves or sends. Such work
    belongs behind the check, where the form is used.
    """
    if not is_form(form):
        raise TypeError(f"{form!r} is no dataclass with ux-valio fields")
    types: dict[str, Any] = {}
    for f in fields(form):
        field, where = f.default, f"{form.__qualname__}.{f.name}"
        if not f.init or not isinstance(field, ValidateProperty):
            raise TypeError(f"{where} has no validator, so a value from outside would not be checked")
        if field.debug is False:
            raise TypeError(f"{where} has debug=False, which hides a refused value")
        if _has_effects(field):
            raise TypeError(f"{where} has a post_set or task_ hook; save after fill(), not in the form")
        types[f.name] = f.type
    return types


def fill(form: type[T], values: Mapping[str, Any]) -> T:
    """Build ``form`` from ``values``, or raise ``FormErrors`` with every refused field.

    Usage::

        joining = fill(Joining, {"email": "ada@example.com", "age": 36})

    A field whose type has no ``None`` needs a value or a default. Blank
    text is no value where the type has ``None``. A hook may read earlier
    fields; it is skipped if one of them was refused. The text of a
    ``ValueError`` from a hook is told to the visitor as it is.
    """
    types = read_fields(form)
    refused = {str(name): "This form has no such field." for name in values if name not in types}
    errors: dict[str, Exception] = {}
    unread: set[str] = set()  # refused, or skipped because of a refused one
    filled: Any = object.__new__(form)
    for f in fields(filled):
        name, annotation = f.name, f.type
        field: Any = f.default
        value = values.get(name)
        optional = annotation in (Any, None) or type(None) in get_args(annotation)
        if value == "" and optional:
            value = None
        if value is None and not optional and field.default is None and field.default_factory is None:
            refused[name] = _read_message(field) or MISSING
            unread.add(name)
            continue
        try:
            field.__set__(filled, value)
        except Exception as err:
            text = _tell(field, value, err, filled, unread)
            unread.add(name)
            if text is not None:
                refused[name], errors[name] = text, err
    if refused:
        raise FormErrors(refused, errors=errors) from None
    check = getattr(filled, "__post_init__", None)
    if check is not None:
        try:
            check()
        except ValueError as err:
            raise FormErrors({}, str(err), {"": err}) from None
    return filled


def _tell(field: Any, value: Any, err: Exception, filled: Any, unread: set[str]) -> str | None:
    """The sentence for a refused value. ``None``: the hook needs a field that was refused."""
    raised = err.errors if isinstance(err, ValidationErrors) else [err]
    rules = [e for e in raised if not getattr(e, "from_hook", False)]
    for bug in rules:
        if not isinstance(bug, _REFUSED):
            raise bug
    if not rules:
        hooks = [e for e in raised if isinstance(e, ValueError)]
        if len(hooks) == len(raised):
            return " ".join(map(str, hooks))
        for bug in raised:
            if isinstance(bug, AttributeError) and bug.obj is filled and bug.name in unread:
                return None
        # A hook before the type check met a value of another type.
        if field.annotation is None or value is None or _annotation_accepts(field.annotation, value):
            raise next(e for e in raised if not isinstance(e, ValueError))
    return _read_message(field) or _describe(field)


def _has_effects(field: Any) -> bool:
    return (
        any(field._processors["post_set"].values())
        or any(any(phase.values()) for phase in field._tasks.values())
        or any(map(_has_effects, getattr(field, "validators", ())))
    )


def _read_message(field: Any) -> str:
    message = field.message
    return str(message() if callable(message) else message or "")


def _describe(field: Any) -> str:
    """The rules of a field as one sentence, or ``NOT_VALID`` for a rule that has no words here."""
    if isinstance(field, AllOf):
        told = [_read_message(item) or _describe(item) for item in field.validators]
        return " ".join(dict.fromkeys(told))
    if getattr(field, "in_choice", None) is not None:
        return "Choose one of the options."
    if getattr(field, "pattern", None) is not None or getattr(field, "not_in_choice", None) is not None:
        return NOT_VALID
    words = _NOUNS.get(field.annotation)
    # A named text (IBAN, host name) has a check of its own, which has no words here.
    named = getattr(type(field), "_validate_named_facade", None) not in (None, Validator._validate_named_facade)
    if words is None or (named and field.annotation is str):
        return NOT_VALID
    parts = [words]
    low, high = getattr(field, "min_value", None), getattr(field, "max_value", None)
    if low is not None and high is not None:
        parts[0] += f" from {low} to {high}"
    elif low is not None:
        parts.append(f"{low} or later" if isinstance(low, datetime.date) else f"{low} or more")
    elif high is not None:
        parts.append(f"{high} or earlier" if isinstance(high, datetime.date) else f"{high} or less")
    for name, text in (("gt", "more than"), ("lt", "less than"), ("value", "exactly"), ("multiple_of", "in steps of")):
        if (bound := getattr(field, name, None)) is not None:
            parts.append(f"{text} {bound}")
    short, long = getattr(field, "min_length", None), getattr(field, "max_length", None)
    exact = getattr(field, "length", None)
    if exact is not None:
        parts = [f"exactly {exact} characters"]
    elif short is not None and long is not None:
        parts = [f"{short} to {long} characters"]
    elif short is not None:
        parts = ["some text" if short == 1 else f"at least {short} characters"]
    elif long is not None:
        parts = [f"at most {long} characters"]
    return f"Enter {', '.join(parts)}."


_NOUNS: dict[Any, str] = {
    str: "some text",
    bool: "yes or no",
    int: "a whole number",
    float: "a number",
    decimal.Decimal | str: "a number",
    datetime.date | str: "a date like 2026-12-30",
    datetime.datetime | str: "a date and time like 2026-12-30T18:00",
}
