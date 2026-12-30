# TypedDict schema

Use a TypedDict when the payload is a **dict** (JSON body, query string,
msgpack) and you do not want a dataclass instance. Pydantic would ask
you to subclass `BaseModel`. Here the TypedDict **is** the schema
(stdlib, no BaseModel). Extra keys fail-closed. `total=False` and
PEP 655 `Required` / `NotRequired` are the TypedDict metaclass
(`__required_keys__`) — hang extras with `Annotated`, or the same
assignment as a dataclass (`name: str = StringValidator()`), then
`@name.pre_validate` / `@name.validator` in the TypedDict body. `self`
in those hooks is the mapping. No Schema twin.

**Where this shows up:** an invite API, a webhook, a settings blob you
round-trip as JSON. Nested TypedDict values recurse. Copy-paste:
`examples/invite.py`.

```python
from dataclasses import dataclass
from typing import Annotated, TypedDict
from ux_valio import EmailValidator, StringValidator, Validator

class Person(TypedDict):
    name: str = StringValidator(min_length=2)
    email: Annotated[str, EmailValidator()]
    age: int

    @name.pre_validate
    def strip_name(self, value):
        return value.strip()

    @name.validator
    def no_digit(self, value):
        if any(char.isdigit() for char in value):
            raise ValueError("digits")

@dataclass
class Signup:
    person: Person = Validator()
```

`Signup(person={"name": "  Ada  ", "email": "ada@example.com", "age": 36})`
stores `{"name": "Ada", "email": "ada@example.com", "age": 36}`.
A leftover key `"admin": True` raises. `age` has no extra hang: it is
checked as `int` by the type door.

`min_length=2` already rejects `""`. The hang is a name policy (no
digits), not a second blank check. Production uniqueness hangs on a
store port — see `examples/invite.py`.

Two ways to attach a validator to a key, same effect:

- `name: str = StringValidator(min_length=2)` — dataclass-shaped, and
  you can hang `@name.pre_validate` because `name` is that descriptor.
- `email: Annotated[str, EmailValidator()]` — PEP 593, useful when you
  do not need a hang on that key.

Omitted `NotRequired` keys skip extras. `ReadOnly` peels like the other
qualifiers.

Key validators run wherever the type holds a TypedDict: in another
TypedDict, a union (`Person | None`), a list, a tuple or the values of a
dict. So do `Annotated` validators inside the type of a key
(`Annotated[str, EmailValidator()] | None`, `list[Annotated[...]]`). A
child TypedDict keeps the validators of its parent's keys. Errors name the
place (`team.members.0.email`). In a union, one member whose type and
validators accept the value is enough. A tuple or set cannot be written
to: a value that a hook in it changed is checked, not stored.

A validator inside a type runs, or the class definition raises a
`TypeError`. It runs in unions, lists, tuples, sets, dicts and
TypedDicts. A type that carries a validator at any other place (`deque`,
`Iterable`, a `NamedTuple`, a class that inherits from `list[Row]`)
is refused. A name that is not defined yet is read with the next value. If
it still cannot be read (an import under `TYPE_CHECKING`) and the rest of
the type has a validator, the assignment raises a `NameError`. Without a
validator in sight the assignment works, and a validator behind that name
is not reported. `fill` always raises the `NameError`.

A class of your own that is no collection, such as a store `Repo[Row]` or
`class Users(Repo[Row])`, is allowed: the value is checked with
`isinstance`, and `Row` only says what the store handles. A validator
written in its arguments (`Repo[Annotated[int, ...]]`) is refused, because
it would not run. A class with `__iter__` or `__contains__` counts as a
collection, and so does a `Protocol`, because a list may fit it.

If your own validator class overrides `validate`, call
`super().validate(...)`: that runs the validators inside the type.

`Annotated` works on a field of an ordinary class too:
`tags: list[Annotated[str, StringValidator(max_length=9)]] = Validator()`.
A hook then gets the object as `self`. Directly on the field
(`name: Annotated[str, ...]`) the validator only checks. If it changes the
value, that is a `TypeError`: make it the default of the field instead.

In one assignment a TypedDict checks a nested value once, also if several
members of a union ask, so its hooks run once for it. A hook that changes
a nested dict or list returns a new one: a refusal of the old object stays
until the assignment ends.

If the payload should be an object with ports and `post_set` persist,
use a dataclass ([workflows](workflows.md)), not a TypedDict. TypedDict
has no generated `__init__` field order for injecting a store — wrap it
in a dataclass field (`person: Person = Validator()`) and put the port
on that outer class, as `examples/invite.py` does.
