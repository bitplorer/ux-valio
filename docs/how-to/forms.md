# Fill a form

A dataclass with ux-valio fields raises at its first refused field, and
the text is for a programmer. A form that a visitor sent needs more: all
refused fields at once, each with a sentence to read. That is `fill`.

**Where:** values from outside, such as a web form, a JSON body or a
file. In your own code, construct the dataclass.

```python
from dataclasses import dataclass
from ux_valio import EmailValidator, FieldError, FormErrors, IntegerValidator, StringValidator, fill

@dataclass
class Joining:
    email: str = EmailValidator()
    password: str = StringValidator(min_length=8, message="Use at least 8 characters.")
    again: str = StringValidator()
    age: int = IntegerValidator(min_value=18)
    nick: str | None = StringValidator(max_length=10)

    @again.post_validate
    def same(self, value: str) -> str:
        if value != self.password:
            raise FieldError("The two passwords differ.")
        return value

joining = fill(Joining, {"email": "ada@example.com", "password": "analytical", "again": "analytical", "age": 36})

try:
    fill(Joining, {"email": "ada", "password": "x", "again": "y"})
except FormErrors as err:
    err.fields
    # {'email': 'Enter an e-mail address like name@example.com.',
    #  'password': 'Use at least 8 characters.',
    #  'age': 'This field is required.'}
```

`joining` is a `Joining`, also for mypy and Pyright. `again` has no error
of its own above, because its hook needs the refused `password`.

## What a visitor reads

The sentence comes from `message=` of the field, else from its rules
(`"Enter a whole number, 18 or more."`). It never has the value in it.
`message=` is a text or a callable, which runs at each refusal:

```python
age: int = IntegerValidator(min_value=18, message=lambda: _("You have to be 18."))
```

A subclass can set `message` for all its fields.

A hook refuses a value with `FieldError("...")`, and the visitor reads that
text. The text of every other error stays away from the visitor, because
`int(value)` or a library may put the value in it. The field is refused with
`message=` or a neutral sentence, and the log says which hook raised what
and where, without the value.

`err.errors` has the raised errors by field, for a log. Their texts do
contain the values.

## Show the rules before sending

`read_rules` gives the rules of each field as data, for the page that has the form:

```python
read_rules(Joining)["password"]  # {"required": True, "min_length": 8}
```

The names are `required`, `min_length`, `max_length`, `min_value` and
`max_value`, and only those that are set are there. `required` means that a
missing value and an empty text are both refused. So a text field has it only
with `required=True` or `min_length=`: without them `fill` takes `""`.
A `PathValidator` field is the exception: its `required` stops only a missing
value, because `fill` reads `""` as the current folder, `Path(".")`.
Lengths are counted by Python `len`, after the `pre_validate` hooks. `fill`
still decides.

## Rules

- A field whose type has no `None` needs a value or a default. With
  `str | None` it may be missing, and blank text is `None`.
- A name that is no field is refused.
- `fill` does not turn text into `int`, `float` or `bool`. Dates, `UUID`
  and `Decimal` take text, as always.
- `True` is refused where the type has `int` and not `bool`, also inside a list, a dict or a
  TypedDict, and before any hook runs. In your own code it is an `int`, as in Python.
- `__post_init__` runs last. The text of its `FieldError` is `err.message`.
- A nested object is a [TypedDict](typed-dict.md) field. An error inside
  it is told at the whole field.
- A `pattern` needs a `max_length` or `length` on the same validator: some
  patterns take minutes on a long text. A longer text is refused before the pattern runs.
- `fill` only checks. A form with a `post_set` or `task_*` hook, with
  `debug=False`, or with a field without a validator is a `TypeError`. This
  counts for the keys of a TypedDict too.
  `read_fields(Joining)` raises the same and returns the types by name.
  A form that saves is a [workflow](workflows.md): construct it.
