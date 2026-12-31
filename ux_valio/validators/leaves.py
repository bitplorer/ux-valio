# SPDX-License-Identifier: MIT
"""Single-concern validator leaves. Each leaf owns its validate methods."""

from __future__ import annotations

import annotationlib
import copy
import functools
import operator
import re
import sys
import types
import typing
import weakref
from collections.abc import (
    AsyncIterable,
    Callable as AbcCallable,
    Collection,
    Container,
    Iterable,
    Mapping,
    MutableMapping,
    MutableSequence,
    MutableSet,
    Sequence,
    Set as AbstractSet,
)
from contextvars import ContextVar
from typing import (
    Annotated, Any, ForwardRef, Generic, Literal, TypeVar, Union, get_args, get_origin, get_type_hints, is_typeddict,
)

from ux_valio.descriptor import _owner_store_annotation
from ux_valio.errors import continue_or_raise, raise_collected
from ux_valio.pattern import PatternType
from ux_valio.validators.base import (
    ValidateProperty,
    _register_annotation_checker,
    _register_typed_dict_checker,
)
from ux_valio.validators.bounds import read_bound

_TYPED_DICT_QUALIFIERS = tuple(
    qualifier
    for qualifier in (
        getattr(typing, "Required", None),
        getattr(typing, "NotRequired", None),
        getattr(typing, "ReadOnly", None),
    )
    if qualifier is not None
)
_ELEMENT_ORIGINS = (
    list, tuple, set, frozenset,
    Sequence, MutableSequence, AbstractSet, MutableSet, Collection,
)
# A value of these holds no value of their arguments.
_WITHOUT_ITEMS = (Literal, type, AbcCallable)
_TYPE_ALIAS_TYPE = getattr(typing, "TypeAliasType", None)
_NAMED_TYPES = (TypeVar, typing.TypeAliasType)  # they know the module they were written in


def _peel_annotation(annotation: Any) -> Any:

    if _TYPE_ALIAS_TYPE is not None and isinstance(annotation, _TYPE_ALIAS_TYPE):
        inner = getattr(annotation, "__value__", None)
        return _PeelFail if inner is None else inner
    supertype = getattr(annotation, "__supertype__", None)
    if supertype is not None and get_origin(annotation) is None:
        return supertype
    return annotation


class _PeelFailType:
    __slots__ = ()


_PeelFail = _PeelFailType()


def _check_annotated(value: Any, args: tuple[Any, ...], seen: Any) -> bool:
    return bool(args) and is_instance_of(value, args[0], seen)


def _check_union(value: Any, args: tuple[Any, ...], seen: Any) -> bool:
    """``seen`` has the answers of this check, so nested unions ask each question once.

    It holds the value and the members too: an id is only unique while they live.
    """
    if not args:
        return True
    if not isinstance(value, Collection) or isinstance(value, (str, bytes)):
        return any(is_instance_of(value, arg, seen) for arg in args)
    key = (id(value), *map(id, args))
    if key not in seen:
        seen[key] = (any(is_instance_of(value, arg, seen) for arg in args), value, args)
    return seen[key][0]


def _check_none(value: Any, args: tuple[Any, ...], seen: Any) -> bool:
    return value is None


def _check_literal(value: Any, args: tuple[Any, ...], seen: Any) -> bool:
    return value in args


def _check_callable(value: Any, args: tuple[Any, ...], seen: Any) -> bool:
    return _isinstance_closed(value, AbcCallable)


def _exact_type(typ: type, matcher: Any):
    """``isinstance(value, typ)`` then the same-shape matcher."""

    def check(value: Any, args: tuple[Any, ...], seen: Any) -> bool:
        return isinstance(value, typ) and matcher(value, args, seen)

    return check


# Set by ``fits_only_as_bool``: a JSON ``true`` is no number, but Python's ``bool`` is an ``int``.
_BOOL_IS_NO_INT: ContextVar[bool] = ContextVar("bool_is_no_int", default=False)


def _isinstance_closed(value: Any, target: Any) -> bool:
    if target is int and isinstance(value, bool) and _BOOL_IS_NO_INT.get():
        return False
    try:
        return isinstance(value, target)
    except TypeError:
        return False


def _elements_match(value: Any, args: tuple[Any, ...], seen: Any) -> bool:
    if not args:
        return True
    return all(is_instance_of(item, args[0], seen) for item in value)


def _mapping_match(value: Any, args: tuple[Any, ...], seen: Any) -> bool:
    if not args:
        return True
    if len(args) != 2:
        return False
    key_annotation, value_annotation = args
    return all(
        is_instance_of(key, key_annotation, seen) and is_instance_of(item, value_annotation, seen)
        for key, item in value.items()
    )


def _tuple_match(value: Any, args: tuple[Any, ...], seen: Any) -> bool:
    if len(args) == 2 and args[1] is Ellipsis:
        return all(is_instance_of(item, args[0], seen) for item in value)
    if len(value) != len(args):
        return False
    return all(is_instance_of(item, arg, seen) for item, arg in zip(value, args, strict=True))


# Type-door tables live next to ``is_instance_of``, not on ``TypeValidator``.
_ORIGIN_CHECKERS = {
    Annotated: _check_annotated,
    Union: _check_union,
    types.UnionType: _check_union,
    type(None): _check_none,
    Literal: _check_literal,
    list: _exact_type(list, _elements_match),
    set: _exact_type(set, _elements_match),
    frozenset: _exact_type(frozenset, _elements_match),
    dict: _exact_type(dict, _mapping_match),
    tuple: _exact_type(tuple, _tuple_match),
    AbcCallable: _check_callable,
}

_ORIGIN_GROUPS = (
    ((Mapping, MutableMapping), _mapping_match),
    ((AbstractSet, MutableSet), _elements_match),
    ((Sequence, MutableSequence), _elements_match),
    ((Collection,), _elements_match),
)


def is_instance_of(value: Any, annotation: Any, seen: Any = None) -> bool:
    """Value vs annotation at set. Twin of ``is_subclass_of`` (bind)."""
    if annotation is None or annotation is Any:
        return True
    peeled = _peel_annotation(annotation)
    if peeled is _PeelFail:
        return False
    if peeled is not annotation:
        return is_instance_of(value, peeled, seen)
    # Concrete classes (int, str, Enum) skip origin tables.
    if isinstance(annotation, type) and get_origin(annotation) is None:
        if is_typeddict(annotation):
            return _typed_dict_match(value, annotation, {} if seen is None else seen)
        return _isinstance_closed(value, annotation)
    if isinstance(annotation, str):
        return False
    if seen is None:
        seen = {}
    if isinstance(annotation, TypeVar):
        if annotation.__constraints__:
            return _check_union(value, annotation.__constraints__, seen)
        if annotation.__bound__ is not None:
            return is_instance_of(value, annotation.__bound__, seen)
        return False
    origin = get_origin(annotation)
    args = get_args(annotation)
    checker = _ORIGIN_CHECKERS.get(origin)
    if checker is not None:
        return checker(value, args, seen)
    for group, matcher in _ORIGIN_GROUPS:
        if origin in group:
            return isinstance(value, origin) and matcher(value, args, seen)
    target = origin if origin is not None else annotation
    if is_typeddict(target):
        return _typed_dict_match(value, target, seen)
    return _isinstance_closed(value, target)


def fits_only_as_bool(value: Any, annotation: Any) -> bool:
    """``value`` fits, but only because ``True`` or ``False`` in it counts as an ``int``."""
    token = _BOOL_IS_NO_INT.set(True)
    try:
        if is_instance_of(value, annotation):
            return False
    finally:
        _BOOL_IS_NO_INT.reset(token)
    return is_instance_of(value, annotation)


def _unwrap_field_annotation(annotation: Any) -> tuple[Any, tuple[Any, ...]]:
    """Peel ``Annotated`` and TypedDict qualifiers. Keep validator extras.

    Presence is ``TypedDict.__required_keys__`` (the metaclass), not this
    peel. This only exposes the store type and ``Annotated`` metadata.
    """
    extras: list[Any] = []
    while True:
        origin = get_origin(annotation)
        if origin is Annotated:
            args = get_args(annotation)
            annotation = args[0] if args else annotation
            extras.extend(args[1:])
            continue
        if origin in _TYPED_DICT_QUALIFIERS:
            args = get_args(annotation)
            annotation = args[0] if args else annotation
            continue
        return annotation, tuple(extras)


def _annotated_store_type(annotation: Any) -> Any:
    return _unwrap_field_annotation(annotation)[0]


@functools.lru_cache(maxsize=1024)
def _read_hints(schema: Any) -> dict[str, Any]:
    """The keys of a TypedDict, resolved once. A failure is not kept."""
    return get_type_hints(schema, include_extras=True)


def _list_rules(rule: Any) -> list[Any]:
    """The validator, and those that it is composed of."""
    return [rule] + [inner for item in getattr(rule, "validators", ()) for inner in _list_rules(item)]


def _open_annotation(annotation: Any) -> tuple[Any, list[Any]]:
    """The type below aliases, ``Annotated`` and a TypeVar, and the validators on the way."""
    extras: list[Any] = []
    while True:
        annotation, found = _unwrap_field_annotation(annotation)
        extras += [e for e in found if isinstance(e, ValidateProperty)]
        peeled = _peel_annotation(annotation)
        if isinstance(peeled, TypeVar):
            peeled = Union[peeled.__constraints__] if peeled.__constraints__ else peeled.__bound__
        if peeled is annotation or peeled is _PeelFail:
            return annotation, extras
        annotation = peeled


def _list_type_args(annotation: Any, scope: Any) -> list[tuple[Any, Any]]:
    """The type arguments of a TypedDict and its bases, each with the scope it was written in.

    The rule check does not see them: a key has only the bound.
    """
    args = [(arg, scope) for arg in get_args(annotation)]
    schema = get_origin(annotation) or annotation
    for base in getattr(schema, "__orig_bases__", ()):
        if get_origin(base) is not Generic:
            args += _list_type_args(base, schema)
    return args


def _is_opaque(origin: Any) -> bool:
    """A class that is no collection, such as a store: its type arguments say what it handles, not what it holds.

    A protocol is not one: a list may fit it.
    """
    if not isinstance(origin, type) or is_typeddict(origin) or origin in (Union, types.UnionType):
        return False
    return not (getattr(origin, "_is_protocol", False) or issubclass(origin, (Iterable, AsyncIterable, Container)))


def _read_name(name: Any, scope: Any) -> Any:
    """A quoted name in a type, read where ``scope`` (a class, an alias or a TypeVar) was written."""
    ref = ForwardRef(name) if isinstance(name, str) else name
    try:
        if ref.__forward_module__ or getattr(ref, "__owner__", None):  # it knows its own scope
            return ref.evaluate()
        module = sys.modules.get(scope.__module__)
        return ref.evaluate(globals=vars(module) if module else {}, owner=scope)
    except AttributeError as err:  # ``module.Name``
        raise NameError(str(err), name=err.name) from err


def _read_type_rules(annotation: Any, scope: Any) -> tuple[list[Any], list[NameError]]:
    """Every validator that a type carries, at any place, and the names that cannot be read.

    With such a name the type counts as unreadable: the validators are only those in sight.
    ``scope`` is where the type was written. Inside an opaque class only a validator that is
    written there counts, not the keys of a TypedDict, and a name may stay unread.
    """
    found: list[Any] = []
    missing: list[NameError] = []
    passed: dict[tuple[int, int, bool], Any] = {}  # holds the types: an id is only unique while they live
    todo = [(annotation, scope, False)]
    while todo:
        annotation, scope, inside = todo.pop()
        key = (id(annotation), id(scope), inside)
        if key in passed:
            continue
        passed[key] = annotation, scope
        try:
            if isinstance(annotation, (str, ForwardRef)):
                annotation = _read_name(annotation, scope)
            if isinstance(annotation, _NAMED_TYPES):
                scope = annotation
            origin = get_origin(annotation) or annotation
            if origin in _WITHOUT_ITEMS:
                continue
            for extra in getattr(annotation, "__metadata__", ()):
                if isinstance(extra, ValidateProperty):
                    found += _list_rules(extra)
                    todo += [(part, scope, inside) for part in _read_run_types(extra)]
            args = get_args(annotation)
            parts = [_peel_annotation(annotation), _peel_annotation(origin), *(args[:1] if origin is Annotated else args)]
            if isinstance(annotation, TypeVar):
                parts += [*annotation.__constraints__, annotation.__bound__]
        except NameError as err:
            if not inside:
                missing.append(err)
            continue
        inside = inside or _is_opaque(origin)
        todo += [(part, scope, inside) for part in parts]
        if not isinstance(origin, type):
            continue
        if is_typeddict(origin) or issubclass(origin, tuple) and hasattr(origin, "_fields"):
            if inside:
                continue
            try:
                keys = _read_hints(origin)
            except (NameError, AttributeError) as err:  # AttributeError: a quoted ``module.Name``
                missing.append(NameError(str(err), name=err.name))
                keys = annotationlib.get_annotations(origin, format=annotationlib.Format.FORWARDREF)
            todo += [(part, origin, inside) for part in keys.values()]
            on_keys = [_read_key_validator(origin, key) for key in keys]
            found += [rule for item in on_keys if item is not None for rule in _list_rules(item)]
        for cls in origin.__mro__:
            todo += [(base, cls, inside) for base in cls.__dict__.get("__orig_bases__", ())]
    return found, missing


def _reject_unreached(annotation: Any, scope: Any, where: str, passed: dict[int, Any]) -> None:
    """TypeError for a rule at a place that ``_KeyRules._descend`` does not visit."""
    if id(annotation) in passed or isinstance(annotation, (str, ForwardRef)):
        return  # a quoted name inside a type: the type door refuses every value
    passed[id(annotation)] = annotation
    if isinstance(annotation, _NAMED_TYPES):
        scope = annotation
    opened, extras = _open_annotation(annotation)
    parts = [part for extra in extras for part in _read_run_types(extra)]
    origin = get_origin(opened) or opened
    lost: list[tuple[Any, Any]] = []
    if is_typeddict(origin):
        parts += _read_hints(origin).values()
        lost = _list_type_args(opened, scope)
    elif origin in (Union, types.UnionType, dict, Mapping, MutableMapping, *_ELEMENT_ORIGINS):
        parts += get_args(opened)
    else:
        lost = [(opened, scope)]
    for item, written_in in lost:
        if _read_type_rules(item, written_in)[0]:
            raise TypeError(f"{where}: a rule inside {opened} would not run, use a list, tuple, set or dict")
    for part in parts:
        _reject_unreached(part, scope, where, passed)


def _read_run_types(field: Any) -> list[Any]:
    """The types whose rules run when ``field`` checks a value."""
    items = [item for item in _list_rules(field) if item._runs_type_rules]
    for item in items:
        item._take_subscript_annotation()
    return [item.annotation for item in items if item.annotation is not None]


def _reject_unreached_rules(field: Any, owner: type, at_bind: bool) -> bool:
    """TypeError if a rule in the type of the field would not run. False if the type cannot be read yet.

    With a value to check, an unreadable type that has a rule in sight is a NameError.
    """
    where = f"{owner.__name__}.{field.name}"
    written = _owner_store_annotation((getattr(owner, "__annotations__", None) or {}).get(field.name))[1]
    run = _read_run_types(field)
    in_written, missing = _read_type_rules(written, owner)
    in_run = []
    for annotation in run:
        rules, names = _read_type_rules(annotation, owner)
        in_run += rules
        missing += names
    if missing:
        if not at_bind and (in_written or in_run):
            raise NameError(f"{where}: {missing[0]}, so its validators cannot be read", name=missing[0].name)
        return False
    passed: dict[int, Any] = {}
    for annotation in (written, *run):
        _reject_unreached(annotation, owner, where, passed)
    # ``_KeyRules`` runs the type of a key, whatever validator the key has.
    if not is_typeddict(owner) and {id(rule) for rule in in_written} - {id(rule) for rule in in_run}:
        raise TypeError(f"{where}: {type(field).__name__} does not run the rules in the type, use Validator()")
    return True


def _typed_dict_match(value: Any, annotation: Any, seen: Any) -> bool:
    """Mapping vs TypedDict using the metaclass keys, not a second parser.

    ``__required_keys__`` is what ``total=`` / ``Required`` / ``NotRequired``
    already computed. Extra keys fail-closed. Value types peel qualifiers
    then ``is_instance_of``.
    """
    if not isinstance(value, Mapping) or isinstance(value, (str, bytes)):
        return False
    try:
        hints = _read_hints(annotation)
    except Exception:
        return False
    required = getattr(annotation, "__required_keys__", frozenset(hints))
    keys = frozenset(value)
    if not required <= keys:
        return False
    extra = keys - frozenset(hints)
    extra_items = getattr(annotation, "__extra_items__", None)
    closed = getattr(annotation, "__closed__", None)
    if extra:
        if extra_items is not None and extra_items is not type(None):
            if not all(is_instance_of(value[key], extra_items, seen) for key in extra):
                return False
        elif closed is False:
            pass
        else:
            return False
    for key, field_ann in hints.items():
        if key not in value:
            continue
        if not is_instance_of(value[key], _annotated_store_type(field_ann), seen):
            return False
    return True


def _read_key_validator(schema: Any, key: str) -> Any:
    """The class-body default of ``key``, from this TypedDict or a parent.

    A TypedDict has no parent in its MRO, only in ``__orig_bases__``.
    """
    attr = schema.__dict__.get(key)
    if isinstance(attr, ValidateProperty):
        return attr
    for base in getattr(schema, "__orig_bases__", ()):
        base = get_origin(base) or base
        if is_typeddict(base):
            attr = _read_key_validator(base, key)
            if attr is not None:
                return attr
    return None


class _Visit:
    """What the rules did to one container: ``changed`` keys, None if refused."""

    __slots__ = ("value", "keys", "items", "inner", "changed")

    def __init__(self, value: Any) -> None:
        self.value = value
        self.keys, self.items = self.read()
        self.inner: list[_Visit] = []
        self.changed: list[tuple[Any, Any]] | None = None

    def read(self) -> tuple[list[Any], list[Any]]:
        if isinstance(self.value, Mapping):
            return list(self.value), [self.value[key] for key in self.value]
        return list(range(len(self.value))), list(self.value)

    def is_as_before(self) -> bool:
        keys, items = self.read()
        return keys == self.keys and all(map(operator.is_, items, self.items))


class _KeyRules:
    """Run the validators of TypedDict keys, wherever the annotation has them.

    The type door already accepted the value. ``mapping`` is the TypedDict
    the hooks get as ``self``, or the object that has the field. ``place`` is the
    container and key that hold the value.
    """

    def __init__(self, collect: bool) -> None:
        self.collect = collect
        self.written: list[tuple[Any, Any, Any]] = []
        # Type answers for ``is_instance_of``. A union asks before its member writes.
        self.seen: dict[Any, Any] = {}
        # A TypedDict answers once for a value, whatever union members ask. Its
        # rules see nothing outside of it. Holds the value: an id is only unique
        # while it lives.
        self.known: dict[tuple[int, Any], _Visit] = {}
        self.visits: list[_Visit] = []  # accepted, in the container that is visited now

    def visit(
        self, value: Any, annotation: Any, label: Any, mapping: Any = None, place: Any = None, attr: Any = None
    ) -> None:
        annotation, found = _open_annotation(annotation)
        extras = [e for e in found if e is not attr]
        if attr is not None:
            extras.insert(0, attr)
        errors: list[BaseException] = []
        for extra in extras:
            try:
                value = self._run(extra, value, label, mapping, place)
            except Exception as err:
                continue_or_raise(self.collect, errors, err)
        try:
            self._descend(value, annotation, label, mapping, place)
        except Exception as err:
            continue_or_raise(self.collect, errors, err)
        raise_collected(errors, name=label)

    def _run(self, extra: Any, value: Any, label: Any, mapping: Any, place: Any) -> Any:
        # Errors name ``person.email``. A copy, because other threads use ``extra``.
        extra = copy.copy(extra)
        extra.name = label
        value = extra._run_pre_set(mapping, value)
        container: Any = place[0] if place else None
        if isinstance(container, (MutableMapping, MutableSequence)):
            key: Any = place[1]
            self.written.append((container, key, container[key]))
            container[key] = value
        extra._run_post_set(mapping, value)
        return value

    def _descend(self, value: Any, annotation: Any, label: Any, mapping: Any, place: Any) -> None:
        origin = get_origin(annotation) or annotation
        args = get_args(annotation)
        if origin in (Union, types.UnionType):
            self._visit_union(value, args, label, mapping, place)
            return
        parts: list[tuple[Any, Any, Any]]  # key, annotation, class-body default
        schema = None
        if is_typeddict(origin) and isinstance(value, Mapping):
            schema = origin
            known = self.known.get((id(value), schema))
            if known is not None and known.changed is None:
                raise ValueError(f"{label} is no valid {schema.__name__}")
            if known is not None and self._write_again(known):
                return
            mapping = value
            hints = _read_hints(origin)
            parts = [(k, hint, _read_key_validator(origin, k)) for k, hint in hints.items() if k in value]
        elif all(isinstance(arg, type) and not is_typeddict(arg) and not get_origin(arg) for arg in args):
            return  # ``list[int]``: nothing to run
        elif origin in (dict, Mapping, MutableMapping) and isinstance(value, Mapping):
            for key in value:
                self.visit(key, args[0], label, mapping)
            parts = [(key, args[1], None) for key in value]
        elif origin is tuple and args[-1] is not Ellipsis and isinstance(value, tuple):
            parts = [(index, arg, None) for index, arg in enumerate(args)]
        elif origin in _ELEMENT_ORIGINS and isinstance(value, Collection):
            if not isinstance(value, Sequence):
                value = tuple(value)
            parts = [(index, args[0], None) for index in range(len(value))]
        else:
            return
        errors: list[BaseException] = []
        outer, visit = self.visits, _Visit(value)
        self.visits = visit.inner
        if schema is not None:
            self.known[id(value), schema] = visit
        try:
            for key, part, attr in parts:
                try:
                    self.visit(value[key], part, f"{label}.{key}" if label else key, mapping, (value, key), attr)
                except Exception as err:
                    continue_or_raise(self.collect, errors, err)
        finally:
            self.visits = outer
        raise_collected(errors, name=label)
        now = dict(zip(*visit.read()))
        visit.changed = [
            (key, now[key]) for key, old in zip(visit.keys, visit.items) if key in now and now[key] is not old
        ]
        outer.append(visit)

    def _write_again(self, known: _Visit) -> bool:
        """After a roll back: the accepted writes. False if a hook changed the value since."""
        visits = [known]
        for visit in visits:  # grows
            if not visit.is_as_before():
                return False
            visits += visit.inner
        for visit in visits:
            for key, new in visit.changed or ():
                self.written.append((visit.value, key, visit.value[key]))
                visit.value[key] = new
        self.visits.append(known)
        return True

    def _visit_union(self, value: Any, args: Any, label: Any, mapping: Any, place: Any) -> None:
        """One member whose type and rules accept the value is enough."""
        first: Exception | None = None
        for arg in args:
            if not is_instance_of(value, arg, self.seen):
                continue
            mark, accepted = len(self.written), len(self.visits)
            try:
                self.visit(value, arg, label, mapping, place)
                return
            except Exception as err:
                first = first or err
                del self.visits[accepted:]
                while len(self.written) > mark:
                    container, key, old = self.written.pop()
                    container[key] = old
        raise first or TypeError(f"{label} fits no member of its type")


def _validate_typed_dict(owner: Any, value: Any, annotation: Any = None, instance: Any = None) -> None:
    """Run the validators inside the type: on the keys of a TypedDict, and in ``Annotated``.

    ``name: str = StringValidator()`` on the TypedDict is the same default
    as a dataclass field: ``type`` calls ``__set_name__``, so ``_owner``
    is that class. ``pre_set`` write-back then ``post_set``. ``self`` in
    those hooks is the mapping. Outside of a TypedDict it is ``instance``.
    """
    if annotation is None:
        annotation = getattr(owner, "annotation", None)
    if annotation is None or value is None:
        return
    name, holder = getattr(owner, "name", None), [value]
    _KeyRules(getattr(owner, "collect_all", True)).visit(value, annotation, name, instance, (holder, 0))
    if holder[0] is not value and holder[0] != value:
        # Only the field's own validator can replace what is stored.
        raise TypeError(f"{name}: a validator in Annotated changed the value, make it the default of the field")


class TypeValidator(ValidateProperty):
    """Single-concern type door. ``is_instance_of`` owns the origin tables."""

    _runs_type_rules = True

    def validate(self, instance: Any = None, value: Any = None) -> None:
        self._validate_type(instance, value)


class _NoValueError(ValueError):
    """There is no value where one is required. ``fill`` has a sentence of its own for it."""


class RequiredValidator(ValidateProperty):
    """Refuses ``None`` and the empty text, as ``required`` of an HTML field does."""

    def __init__(self, required: bool | None = None, **kwargs: Any) -> None:
        if required is not None and not isinstance(required, bool):
            raise TypeError(
                f"required expected type bool value, got {type(required).__name__} type instead"
            )
        self.required = required
        super().__init__(**kwargs)

    def _validate_required(self, instance: Any, value: Any) -> None:
        if getattr(self, "required", None) is True and (value is None or (isinstance(value, str) and not value)):
            raise _NoValueError(f"{self.name} requires value, got {value!r} instead")

    def validate(self, instance: Any = None, value: Any = None) -> None:
        self._validate_required(instance, value)


class PatternValidator(ValidateProperty):
    def __init__(self, pattern: Any = None, **kwargs: Any) -> None:
        self.pattern = pattern
        # Host regex cache, same pair as ``Validator``. Unrelated to
        # native ``compile_*`` / ``apply_*``.
        self._pattern_compiled: re.Pattern[Any] | None = None
        self._pattern_source: Any = object()
        super().__init__(**kwargs)

    def _compiled_finder(self: Any, source: str | bytes) -> re.Pattern[Any]:
        """Return the cached ``re.Pattern`` for ``source``.

        ``_pattern_compiled`` is that pattern. ``_pattern_source`` is
        the source it was built from, or a sentinel before the first
        compile. Host regex cache only — unrelated to native
        ``compile_*`` / ``apply_*``.
        """
        compiled = getattr(self, "_pattern_compiled", None)
        if compiled is not None and source == getattr(self, "_pattern_source", object()):
            return compiled
        compiled = re.compile(source)
        self._pattern_compiled = compiled
        self._pattern_source = source
        return compiled

    def _validate_pattern(self, instance: Any, value: Any) -> None:
        pattern = getattr(self, "pattern", None)
        if pattern is None:
            return
        source = pattern.pattern if isinstance(pattern, PatternType) else pattern
        if value is None:
            return
        if isinstance(source, bytes):
            if not isinstance(value, bytes):
                raise TypeError(
                    f"{self.name} expects bytes to match a bytes pattern, "
                    f"got {type(value).__name__} type instead"
                )
            matched: str | bytes = value
        elif isinstance(source, str):
            if not isinstance(value, str):
                raise TypeError(
                    f"{self.name} expects str to match a str pattern, "
                    f"got {type(value).__name__} type instead"
                )
            matched = value
        else:
            raise TypeError(
                f"{self.name} pattern must be str or bytes, "
                f"got {type(source).__name__} type instead"
            )
        for longest in (getattr(self, "length", None), getattr(self, "max_length", None)):
            if longest is not None and len(matched) > longest:
                return  # The length rule refuses it, and a pattern can be slow on a long text.
        if not PatternValidator._compiled_finder(self, source).findall(matched):
            label = pattern.alias if isinstance(pattern, PatternType) and pattern.alias else pattern
            raise ValueError(f"{self.name} must have the pattern {label}")

    def validate(self, instance: Any = None, value: Any = None) -> None:
        self._validate_pattern(instance, value)


class ReassignValidator(ValidateProperty):
    def __init__(self, reassign: bool | None = None, **kwargs: Any) -> None:
        if reassign is not None and not isinstance(reassign, bool):
            raise TypeError(
                f"reassign expected type bool value, got {type(reassign).__name__} type instead"
            )
        self.reassign = reassign
        self._assignment_counts: dict[int, int] = {}
        self._assignment_alive: dict[int, weakref.ref[Any]] = {}
        super().__init__(**kwargs)

    def _watch_assignment(self: Any, obj: Any) -> int:

        oid = id(obj)

        def _drop(_ref: Any, key: int = oid) -> None:
            self._assignment_counts.pop(key, None)
            self._assignment_alive.pop(key, None)

        try:
            self._assignment_alive[oid] = weakref.ref(obj, _drop)
        except TypeError:
            pass
        return oid

    def _notify_pre_set(self: Any, obj: Any) -> None:
        if getattr(self, "reassign", None) is not False:
            return
        self._assignment_counts.setdefault(self._watch_assignment(obj), 0)

    def _notify_post_set(self: Any, obj: Any) -> None:
        if getattr(self, "reassign", None) is not False:
            return
        oid = self._watch_assignment(obj)
        self._assignment_counts[oid] = self._assignment_counts.get(oid, 0) + 1

    def _post_delete(self: Any, instance: Any, value: Any) -> Any:
        oid = id(instance)
        self._assignment_counts.pop(oid, None)
        self._assignment_alive.pop(oid, None)
        return value

    def _validate_reassignment(self, instance: Any, value: Any) -> None:
        if getattr(self, "reassign", None) is not False:
            return
        counts = getattr(self, "_assignment_counts", {})
        if counts.get(id(instance), 0) >= 1:
            raise AttributeError(
                f"{self.name} can be assigned only once, "
                f"attempted to reassign with value '{value}' instead"
            )

    def validate(self, instance: Any = None, value: Any = None) -> None:
        self._validate_reassignment(instance, value)


class MultipleValidator(ValidateProperty):
    def __init__(self, multiple_of: Any = None, **kwargs: Any) -> None:
        self.multiple_of = multiple_of
        super().__init__(**kwargs)

    def _validate_multiple_of(self, instance: Any, value: Any) -> None:
        multiple_of = read_bound(self, "multiple_of")
        if multiple_of is None or value is None:
            return
        try:
            if multiple_of == 0:
                is_multiple = value == 0
            else:
                is_multiple = value % multiple_of == 0
        except ArithmeticError:  # a Decimal that is infinite or too large for ``%``
            is_multiple = False
        if not is_multiple:
            raise ValueError(
                f"{self.name} expect the value multiple of {multiple_of}, got {value} instead"
            )

    def validate(self, instance: Any = None, value: Any = None) -> None:
        self._validate_multiple_of(instance, value)


class ChoiceValidator(ValidateProperty):
    def __init__(
        self,
        in_choice: Any = None,
        not_in_choice: Any = None,
        **kwargs: Any,
    ) -> None:
        self.in_choice = in_choice
        self.not_in_choice = not_in_choice
        type(self)._reject_non_container("in_choice", in_choice)
        type(self)._reject_non_container("not_in_choice", not_in_choice)
        super().__init__(**kwargs)

    @staticmethod
    def _reject_non_container(label: str, container: Any) -> None:
        """Choice values must support ``in``. ``None`` is unspecified."""
        if container is None:
            return
        if not isinstance(container, Container):
            raise TypeError(
                f"{label} expected a container, got {type(container).__name__} type instead"
            )

    def _validate_choice(self, instance: Any, value: Any) -> None:
        in_choice = getattr(self, "in_choice", None)
        not_in_choice = getattr(self, "not_in_choice", None)
        if in_choice is not None and value is not None and value not in in_choice:
            raise ValueError(
                f"{self.name} expect values in {in_choice}, got {value} as value instead"
            )
        if not_in_choice is not None and value is not None and value in not_in_choice:
            raise ValueError(
                f"{self.name} does not expect values in {not_in_choice}, "
                f"got {value} as value instead"
            )

    def validate(self, instance: Any = None, value: Any = None) -> None:
        self._validate_choice(instance, value)


_register_annotation_checker(is_instance_of)
_register_typed_dict_checker(_validate_typed_dict)
