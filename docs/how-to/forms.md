# Fill a form

A dataclass with ux-valio fields raises at its first refused field, and
the text is for a programmer. A form that a visitor sent needs more: all
refused fields at once, each with a sentence to read. That is `fill`.

**Where:** values from outside, such as a web form, a JSON body or a
file. In your own code, construct the dataclass.

```python
from dataclasses import dataclass
from ux_valio import EmailValidator, FormErrors, IntegerValidator, StringValidator, fill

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
            raise ValueError("The two passwords differ.")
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

A subclass can set `message` for all its fields. The text of a
`ValueError` that a hook raises is shown as you wrote it. Any other error
in a hook is a bug and passes through, unless the value had a wrong type.

`err.errors` has the raised errors by field, for a log. Their texts do
contain the values.

## Rules

- A field whose type has no `None` needs a value or a default. With
  `str | None` it may be missing, and blank text is `None`.
- A name that is no field is refused.
- `fill` does not turn text into `int`, `float` or `bool`. Dates, `UUID`
  and `Decimal` take text, as always.
- `__post_init__` runs last. Its `ValueError` is `err.message`.
- A nested object is a [TypedDict](typed-dict.md) field. An error inside
  it is told at the whole field.
- `fill` only checks. A form with a `post_set` or `task_*` hook, with
  `debug=False`, or with a field without a validator is a `TypeError`.
  `read_fields(Joining)` raises the same and returns the types by name.
  A form that saves is a [workflow](workflows.md): construct it.
