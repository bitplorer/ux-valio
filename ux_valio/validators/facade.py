# SPDX-License-Identifier: MIT
"""Descriptor field default that runs concern leaves in a fixed order.

Concern leaves own the validate methods. ``Validator`` does not inherit those
leaves; it calls the same implementations, in order, on one path.
Hang ``pre_validate`` / ``post_set`` / ``task_*`` here, or on a compose root after ``&`` / ``AllOf``.
"""

from __future__ import annotations

from typing import Any, Callable, Iterable, TypeVar

from ux_valio.descriptor import _UNSET
from ux_valio.errors import continue_or_raise, raise_collected, run_steps
from ux_valio.validators._native import apply_native_bounds, bind_native_plan
from ux_valio.validators.base import ValidateProperty
from ux_valio.validators.hooks import _SET_PHASE_MASK
from ux_valio.validators.leaves import (
    ChoiceValidator,
    MultipleValidator,
    PatternValidator,
    ReassignValidator,
    RequiredValidator,
    TypeValidator,
)
from ux_valio.validators.length import LengthValidator
from ux_valio.validators.value import ValueValidator

T = TypeVar("T")
ValidateStep = Callable[[Any, Any, Any], Any]


class ValidationPath:
    """Ordered unique concern callables. A second ``validate()`` is a new pass."""

    def __init__(self, units: Iterable[ValidateStep]) -> None:
        units = tuple(units)
        seen: set[ValidateStep] = set()
        for unit in units:
            if unit in seen:
                raise ValueError(f"validation path double-call: {unit!r}")
            seen.add(unit)
        self.units = units

    def run(
        self,
        owner: Any,
        instance: Any,
        value: Any,
        collect_all: bool = True,
    ) -> None:
        """Run unique units. Uniqueness is ``__init__``; no per-pass set/list."""
        units = self.units
        if owner is not None:
            path = getattr(type(owner), "validation_path", None)
            active = getattr(owner, "_active_units", None)
            if path is self and path is Validator.validation_path and active is not None:
                units = active
        if not collect_all:
            for unit in units:
                unit(owner, instance, value)
            return
        errors: list[BaseException] = []
        for unit in units:
            try:
                unit(owner, instance, value)
            except Exception as err:
                continue_or_raise(True, errors, err)
        raise_collected(errors, name=getattr(owner, "name", None))


DEFAULT_PATH_UNITS = (
    ReassignValidator._validate_reassignment,
    TypeValidator._validate_type,
    RequiredValidator._validate_required,
    PatternValidator._validate_pattern,
    MultipleValidator._validate_multiple_of,
    LengthValidator._validate_length,
    ValueValidator._validate_value,
    ChoiceValidator._validate_choice,
)

_LENGTH_BOUNDS = ("min_length", "length", "max_length")
_VALUE_BOUNDS = ("min_value", "gt", "value", "max_value", "lt")


def _specified_units(owner: Any) -> tuple[ValidateStep, ...]:
    """Default-path units whose bound is set. Type always (annotation may bind later)."""
    units: list[ValidateStep] = []
    if getattr(owner, "reassign", None) is False:
        units.append(ReassignValidator._validate_reassignment)
    units.append(TypeValidator._validate_type)
    if getattr(owner, "required", None) is True:
        units.append(RequiredValidator._validate_required)
    if getattr(owner, "pattern", None) is not None:
        units.append(PatternValidator._validate_pattern)
    if getattr(owner, "multiple_of", None) is not None:
        units.append(MultipleValidator._validate_multiple_of)
    if any(getattr(owner, name, None) is not None for name in _LENGTH_BOUNDS):
        units.append(LengthValidator._validate_length)
    if any(getattr(owner, name, None) is not None for name in _VALUE_BOUNDS):
        units.append(ValueValidator._validate_value)
    if getattr(owner, "in_choice", None) is not None or getattr(
        owner, "not_in_choice", None
    ) is not None:
        units.append(ChoiceValidator._validate_choice)
    return tuple(units)


class Validator(ValidateProperty[T]):
    """Descriptor field default that composes concern leaves.

    ``Validator[int]`` declares the stored type (one argument). Named
    facades specialize it (``IntegerValidator`` is ``Validator[int]``).

    Usage::

        n: int = IntegerValidator(min_value=0)

    Specified concerns bind once (``_active_units``). Type always runs;
    ``min_value`` / ``pattern`` / ``reassign=False`` only when passed at
    construct.
    """

    validation_path = ValidationPath(DEFAULT_PATH_UNITS)

    def __init__(
        self,
        default: Any = None,
        default_factory: Any = None,
        name: str | None = None,
        doc: str | None = None,
        required: bool | None = None,
        pattern: Any = None,
        reassign: bool | None = None,
        multiple_of: Any = None,
        min_value: Any = None,
        value: Any = None,
        max_value: Any = None,
        gt: Any = None,
        eq: Any = None,
        lt: Any = None,
        min_length: int | None = None,
        length: int | None = None,
        max_length: int | None = None,
        in_choice: Any = None,
        not_in_choice: Any = None,
        debug: bool | None = None,
        logger: Any = _UNSET,
        collect_all: Any = _UNSET,
        message: Any = None,
    ) -> None:
        if required is not None and not isinstance(required, bool):
            raise TypeError(
                f"required expected type bool value, got {type(required).__name__} type instead"
            )
        if reassign is not None and not isinstance(reassign, bool):
            raise TypeError(
                f"reassign expected type bool value, got {type(reassign).__name__} type instead"
            )
        self.required = required
        self.pattern = pattern
        # Host regex cache, same pair as ``PatternValidator``.
        # ``_pattern_compiled`` is the ``re.Pattern``; ``_pattern_source``
        # is the source it was built from. Unrelated to native
        # ``compile_*`` / ``apply_*``.
        self._pattern_compiled = None
        self._pattern_source = object()
        self.reassign = reassign
        self._assignment_counts: dict[int, int] = {}
        self._assignment_alive: dict[int, Any] = {}
        self.multiple_of = multiple_of
        ValueValidator.bind_bounds(self, min_value, gt, value, eq, max_value, lt)
        LengthValidator.bind_bounds(self, min_length, length, max_length)
        self.in_choice = in_choice
        self.not_in_choice = not_in_choice
        ChoiceValidator._reject_non_container("in_choice", in_choice)
        ChoiceValidator._reject_non_container("not_in_choice", not_in_choice)
        super().__init__(
            default=default,
            default_factory=default_factory,
            name=name,
            doc=doc,
            debug=debug,
            logger=logger,
            collect_all=collect_all,
            message=message,
        )
        self._active_units = _specified_units(self)
        # Four slots: plan | apply (Rust FFI) | run (Python closed entry) |
        # fail_kind — ``_native_plan`` / ``_native_apply`` / ``_native_fail_kind`` /
        # ``_native_run``. Product-PyO3 Rust door is ``_native_apply``.
        # Closed-family Python door is ``_native_run``.
        # Seed None here; ``bind_native_plan`` / ``_clear_native`` are the writers.
        self._native_plan = None
        self._native_apply = None
        self._native_fail_kind = None
        self._native_run = None
        bind_native_plan(self)
        # Shape is fixed at construct: no coerce, no named extra, stock
        # pre-set pipeline. ``_native_run`` / phase mask / logger stay live.
        self._straight_eligible = (
            type(self)._validate_named_facade is Validator._validate_named_facade
            and type(self)._pre_validate is ValidateProperty._pre_validate
            and type(self)._run_pre_set is ValidateProperty._run_pre_set
        )

    def __set__(self, obj: Any, value: Any) -> None:
        """Closed native set when no set-phase hang can change the value.

        Failure uses the full descriptor so collect-all messages stay
        the host wording. Get/delete hangs do not take this off the
        straight line. Coercing facades and named extras stay on the
        full pipeline.
        """
        run = self._native_run
        if (
            run is not None
            and self._straight_eligible
            and (self._phase_mask & _SET_PHASE_MASK) == 0
            and value is not None
            and value is not self
            and self.name is not None
            and self.reassign is not False
            and not self.logger
        ):
            try:
                run(self, value)
                obj.__dict__[self.name] = value
            except Exception:
                ValidateProperty.__set__(self, obj, value)
                return
            if self.errors:
                self.errors.clear()
            return
        if (self._phase_mask & _SET_PHASE_MASK) != 0:
            try:
                self._require_closed(obj)
            except Exception as err:
                self._swallow_or_raise(err)
                return
        ValidateProperty.__set__(self, obj, value)

    @property
    def _runs_type_rules(self) -> bool:
        return TypeValidator._validate_type in self.validation_path.units

    def __set_name__(self, owner: type, name: str) -> None:
        super().__set_name__(owner, name)
        # Annotation may arrive at bind (``Validator[int]``, owner hint).
        # Rebind when still unset; attribute always exists after ``__init__``.
        if self._native_plan is None:
            bind_native_plan(self)

    _watch_assignment = ReassignValidator._watch_assignment

    def _notify_pre_set(self, obj: Any) -> None:
        ReassignValidator._notify_pre_set(self, obj)

    def _notify_post_set(self, obj: Any) -> None:
        ReassignValidator._notify_post_set(self, obj)

    def _post_delete(self, instance: Any, value: Any) -> Any:
        ReassignValidator._post_delete(self, instance, value)
        return super()._post_delete(instance, value)

    def _validate_named_facade(self, instance: Any = None, value: Any = None) -> None:
        """Named-facade extra check after the inherited path. Default is none."""

    def _reject_unless_instance(self, value: Any, expected: type) -> None:
        if value is None:
            return
        if not isinstance(value, expected):
            raise TypeError(
                f"{self.name} expect {expected} type, got {type(value).__name__} type instead"
            )

    def _coerce_str(self, value: Any, conv: Callable[[str], Any], what: str) -> Any:
        if not isinstance(value, str):
            return value
        try:
            return conv(value)
        except (ValueError, TypeError, ArithmeticError) as err:
            raise ValueError(f"{self.name} expects a {what}, got {value!r}") from err

    def _apply_specified_path(self, instance: Any, value: Any) -> None:
        """Native closed plan when bound; else host ``_active_units``."""
        if self._native_plan is not None:
            apply_native_bounds(self, value)
            return
        self.validation_path.run(
            self, instance, value, collect_all=self.collect_all
        )

    def validate(self, instance: Any = None, value: Any = None) -> None:
        run_steps(
            (
                lambda: self._apply_specified_path(instance, value),
                lambda: self._run_custom_validators(instance, value),
                lambda: self._validate_named_facade(instance, value),
            ),
            self.collect_all,
            self.name,
        )
