# SPDX-License-Identifier: MIT
"""mypy/pyright: a filled form is the form, its fields hold the plain types."""

from dataclasses import dataclass
from typing import assert_type

from ux_valio import EmailValidator, IntegerValidator, StringValidator, fill


@dataclass
class Joining:
    email: str = EmailValidator()
    age: int = IntegerValidator(min_value=18, message="You have to be 18.")
    nick: str | None = StringValidator()


joining = fill(Joining, {"email": "ada@example.com", "age": 36})
assert_type(joining, Joining)
assert_type(joining.email, str)
assert_type(joining.age, int)
assert_type(joining.nick, str | None)
