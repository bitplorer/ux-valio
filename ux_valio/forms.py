# SPDX-License-Identifier: MIT
"""Fill a dataclass with values from outside: every field is checked, every refusal is told.

``Joining(email=..., age=...)`` raises at the first refused field, for a
programmer. ``fill(Joining, values)`` goes on, and tells a visitor.
"""

from __future__ import annotations

import datetime
import decimal
import logging
import traceback
from dataclasses import fields, is_dataclass
from functools import lru_cache
from typing import Any, Mapping, TypeVar

from ux_valio.errors import ValidationErrors
from ux_valio.validators.base import AllOf, ValidateProperty, _annotation_accepts
from ux_valio.validators.facade import Validator
from ux_valio.validators.leaves import _NoValueError, _list_rules, _read_type_rules, fits_only_as_bool

T = TypeVar("T")

_log = logging.getLogger(__name__)

MISSING = "This field is required."
NOT_VALID = "This value is not valid."
# What a refused value raises. Anything else is a bug and passes through.
_REFUSED = (ValueError, TypeError, ArithmeticError, FileNotFoundError)


class FieldError(ValueError):
    """Raise it in a hook of a form: its text is for the visitor.

    Usage::

        @again.post_validate
        def same(self, value: str) -> str:
            if value != self.password:
                raise FieldError("The two passwords differ.")
            return value

    ``fill`` shows no other text. ``int(value)`` or a library raises a
    ``ValueError`` too, and that text may hold the value.
    """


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
    return dict(_read_fields(form))


def read_rules(form: type) -> dict[str, dict[str, Any]]:
    """The rules of each field that ``fill`` takes, for a page that shows them before it sends.

    ``required`` (no value and an empty text are both refused), ``min_length``,
    ``max_length``, ``min_value`` and ``max_value``, and only those that are
    set. Other rules, and those inside ``AnyOf``, are told by ``fill`` alone.
    """
    read_fields(form)
    return {f.name: _read_field_rules(f.default, f.type) for f in fields(form)}


def _read_field_rules(field: Any, annotation: Any) -> dict[str, Any]:
    rules = _list_all_of(field)
    told: dict[str, Any] = {}
    refuses_blank = not _annotation_accepts(annotation, "") or any(
        getattr(rule, "required", None) or getattr(rule, "min_length", None) for rule in rules
    )
    if refuses_blank and _needs_value(field, annotation):
        told["required"] = True
    for name, strictest in (("min_length", max), ("max_length", min), ("min_value", max), ("max_value", min)):
        if bounds := [bound for rule in rules if (bound := getattr(rule, name, None)) is not None]:
            told[name] = strictest(bounds)
    return told


def _list_all_of(rule: Any) -> list[Any]:
    """The validators that a value has to pass, each of them."""
    if isinstance(rule, AllOf):
        return [inner for item in rule.validators for inner in _list_all_of(item)]
    return [rule]


def _needs_value(field: Any, annotation: Any) -> bool:
    optional = annotation is None or _annotation_accepts(annotation, None)
    return not optional and field.default is None and field.default_factory is None


@lru_cache(maxsize=1024)  # every fill() needs it
def _read_fields(form: type) -> dict[str, Any]:
    if not is_form(form):
        raise TypeError(f"{form!r} is no dataclass with ux-valio fields")
    types: dict[str, Any] = {}
    for f in fields(form):
        field, where = f.default, f"{form.__qualname__}.{f.name}"
        if not f.init or not isinstance(field, ValidateProperty):
            raise TypeError(f"{where} has no validator, so a value from outside would not be checked")
        in_type, missing = _read_type_rules(f.type, form)
        if missing:
            raise missing[0]
        rules = _list_rules(field) + in_type
        if any(rule.debug is False for rule in rules):
            raise TypeError(f"{where} has debug=False, which hides a refused value")
        if any(map(_has_effects, rules)):
            raise TypeError(f"{where} has a post_set or task_ hook; save after fill(), not in the form")
        if any(map(_has_unbound_pattern, rules)):
            raise TypeError(f"{where} has a pattern without max_length; some patterns take minutes on a long text")
        types[f.name] = f.type
    return types


def fill(form: type[T], values: Mapping[str, Any]) -> T:
    """Build ``form`` from ``values``, or raise ``FormErrors`` with every refused field.

    Usage::

        joining = fill(Joining, {"email": "ada@example.com", "age": 36})

    A field whose type has no ``None`` needs a value or a default. Blank
    text is no value where the type has ``None``. A hook may read earlier
    fields; it is skipped if one of them was refused. A hook refuses a
    value with ``FieldError("a sentence for the visitor")``. Any other
    error in a hook refuses it too, with a neutral sentence, and is logged.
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
        optional = annotation is None or _annotation_accepts(annotation, None)
        if value == "" and optional:
            value = None
        if value is None and _needs_value(field, annotation):
            refused[name] = _read_message(field) or MISSING
            unread.add(name)
            continue
        try:
            if fits_only_as_bool(value, annotation):
                raise TypeError("expect an int, got a bool")
            field.__set__(filled, value)
        except Exception as err:
            text = _tell(f"{form.__qualname__}.{name}", field, value, err, filled, unread)
            unread.add(name)
            if text is not None:
                refused[name], errors[name] = text, err
    if refused:
        raise FormErrors(refused, errors=errors) from None
    check = getattr(filled, "__post_init__", None)
    if check is not None:
        try:
            check()
        except FieldError as err:
            raise FormErrors({}, str(err), {"": err}) from None
        except Exception as err:
            _log_hook(f"{form.__qualname__}.__post_init__", err)
            raise FormErrors({}, "Check the form.", {"": err}) from None
    return filled


def _tell(where: str, field: Any, value: Any, err: Exception, filled: Any, unread: set[str]) -> str | None:
    """The sentence for a refused value. ``None``: the hook needs a field that was refused."""
    raised = err.errors if isinstance(err, ValidationErrors) else [err]
    rules = [e for e in raised if not getattr(e, "from_hook", False)]
    for bug in rules:
        if not isinstance(bug, _REFUSED):
            raise bug
    if not rules:
        if told := [str(e) for e in raised if isinstance(e, FieldError)]:
            return " ".join(told)
        for bug in raised:
            if isinstance(bug, AttributeError) and bug.obj is filled and bug.name in unread:
                return None
        # A hook before the type check met a value of another type.
        if field.annotation is None or value is None or _annotation_accepts(field.annotation, value):
            for error in raised:
                _log_hook(where, error)
            return _read_message(field) or NOT_VALID
    if any(isinstance(e, _NoValueError) for e in rules):
        return _read_message(field) or MISSING
    return _read_message(field) or _describe(field)


def _log_hook(where: str, err: BaseException) -> None:
    # Where it was raised, and not its text: that may hold what the visitor sent.
    _log.error(
        "%s refused a value because a hook raised %s. If the visitor should read why, raise ux_valio.FieldError.\n%s",
        where, type(err).__name__, "".join(traceback.format_tb(err.__traceback__)),
    )


def _has_unbound_pattern(rule: Any) -> bool:
    bounds = (getattr(rule, name, None) for name in ("length", "max_length", "_own_max_length"))
    return getattr(rule, "pattern", None) is not None and all(bound is None for bound in bounds)


def _has_effects(rule: Any) -> bool:
    return any(rule._processors["post_set"].values()) or any(any(phase.values()) for phase in rule._tasks.values())


def _read_message(field: Any) -> str:
    message = field.message
    return str(message() if callable(message) else message or "")


def _is_named(field: Any) -> bool:
    return getattr(type(field), "_validate_named_facade", None) not in (None, Validator._validate_named_facade)


def _describe(field: Any) -> str:
    """The rules of a field as one sentence, or ``NOT_VALID`` for a rule that has no words here."""
    if isinstance(field, AllOf):
        told = [_read_message(item) or _describe(item) for item in field.validators]
        return " ".join(dict.fromkeys(told))
    if getattr(field, "in_choice", None) is not None:
        return "Choose one of the options."
    # ``value`` may be a code that only some know.
    if any(getattr(field, name, None) is not None for name in ("pattern", "not_in_choice", "value")):
        return NOT_VALID
    words = _NOUNS.get(field.annotation)
    # A named text (IBAN, host name) has a check of its own, which has no words here.
    if words is None or (_is_named(field) and field.annotation is str):
        return NOT_VALID
    parts = [words]
    low, high = getattr(field, "min_value", None), getattr(field, "max_value", None)
    if low is not None and high is not None:
        parts[0] += f" from {low} to {high}"
    elif low is not None:
        parts.append(f"{low} or later" if isinstance(low, datetime.date) else f"{low} or more")
    elif high is not None:
        parts.append(f"{high} or earlier" if isinstance(high, datetime.date) else f"{high} or less")
    for name, text in (("gt", "more than"), ("lt", "less than"), ("multiple_of", "in steps of")):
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
