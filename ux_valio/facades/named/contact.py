# SPDX-License-Identifier: MIT
"""How to reach (email, phone, URL, hostname). Parallel to portal.

Does not import sibling named domain modules. Depends on typed
(or the validate door). Public names still re-export from
``ux_valio`` / ``ux_valio.facades.named``.
"""

from __future__ import annotations

import re
import urllib.parse
from collections.abc import Collection
from typing import Any

from ux_valio.facades.typed import StringValidator
from ux_valio.pattern import Pattern, PatternType
from ux_valio.validators.leaves import PatternValidator

_EMAIL_PATTERN = Pattern(
    r"(?:[a-zA-Z0-9!#$%&'*+/=?^_`{|}~-]+(?:\.[a-zA-Z0-9!#$%&'*+/=?^_`{|}~-]+)*|"
    r'"(?:[\x01-\x08\x0b\x0c\x0e-\x1f\x21\x23-\x5b\x5d-\x7f]|'
    r'\\[\x01-\x09\x0b\x0c\x0e-\x7f])*")'
    r"@(?:(?:[a-zA-Z0-9](?:[a-zA-Z0-9-]*[a-zA-Z0-9])?\.)+"
    r"[a-zA-Z0-9](?:[a-zA-Z0-9-]*[a-zA-Z0-9])?|"
    r"\[(?:(?:25[0-5]|2[0-4][0-9]|[01]?[0-9][0-9]?)\.){3}"
    r"(?:25[0-5]|2[0-4][0-9]|[01]?[0-9][0-9]?|[a-zA-Z0-9-]*[a-zA-Z0-9]:"
    r"(?:[\x01-\x08\x0b\x0c\x0e-\x1f\x21-\x5a\x53-\x7f]|"
    r'\\[\x01-\x09\x0b\x0c\x0e-\x7f])+)\])',
    alias="local@example.com",
)
# RFC 5321 path limit. The pattern scans every offset (findall) and is
# super-linear in length, so the bound runs before any regex sees the value.
_EMAIL_MAX_LENGTH = 254


class EmailValidator(StringValidator):
    """Addr-spec identity of the **whole** string (fullmatch).

    Usage::

        email: str = EmailValidator()

    ``PatternValidator`` findall still exists for ``pattern=`` on other
    fields; this facade's extra is fullmatch so a substring address is
    rejected. Stores stripped lowercase (login uniqueness). No MX lookup.
    More than 254 characters is rejected before any regex runs.
    """

    message = "Enter an e-mail address like name@example.com."
    _own_max_length = _EMAIL_MAX_LENGTH  # ``read_fields`` asks whether the pattern is bound

    def __init__(self, pattern: Any = _EMAIL_PATTERN, **kwargs: Any) -> None:
        super().__init__(pattern=pattern, **kwargs)

    def _pre_validate(self, instance: Any, value: Any) -> Any:
        if isinstance(value, str):
            value = value.strip().lower()
        return super()._pre_validate(instance, value)

    def validate(self, instance: Any = None, value: Any = None) -> None:
        # Set path, AllOf / AnyOf members and direct calls all enter here.
        if isinstance(value, str) and len(value) > _EMAIL_MAX_LENGTH:
            raise ValueError(f"{self.name} is not a valid email address")
        super().validate(instance, value)

    def _validate_named_facade(self, instance: Any = None, value: Any = None) -> None:
        if value is None:
            return
        if not isinstance(value, str) or len(value) > _EMAIL_MAX_LENGTH:
            raise ValueError(f"{self.name} is not a valid email address")
        pattern = self.pattern
        source = pattern.pattern if isinstance(pattern, PatternType) else pattern
        if not isinstance(source, str):
            raise ValueError(f"{self.name} is not a valid email address")
        compiled = PatternValidator._compiled_finder(self, source)
        if compiled.fullmatch(value) is None:
            raise ValueError(f"{self.name} is not a valid email address")

class PhoneNumberValidator(StringValidator):
    """Valid number for an explicit ``region=``.

    Usage::

        phone: str = PhoneNumberValidator(region="IN")

    ``region`` is required (ISO 3166-1 alpha-2 as ``phonenumbers``
    understands it). Leftover: valio defaulted to ``instance.region`` or
    ``"IN"`` — pass ``region=`` here. ``region`` is not a kwarg on
    ``Validator``. Engine: ``pip install ux-valio[phonenumbers]``. No
    carrier / geocoder network.
    """

    @staticmethod
    def _require_phonenumbers():
        """Load the optional ``phonenumbers`` engine. No carrier / geocoder network."""
        try:
            import phonenumbers
        except ImportError as err:
            raise ImportError(
                "PhoneNumberValidator requires the phonenumbers extra: "
                "pip install ux-valio[phonenumbers]"
            ) from err
        return phonenumbers

    def __init__(self, *, region: str, **kwargs: Any) -> None:
        if not isinstance(region, str):
            raise TypeError(
                f"region expected type str value, got {type(region).__name__} type instead"
            )
        self._phonenumbers = type(self)._require_phonenumbers()
        if region not in self._phonenumbers.SUPPORTED_REGIONS:
            raise ValueError(
                f"region {region!r} is not a supported phonenumbers region"
            )
        self.region = region
        super().__init__(**kwargs)

    def _validate_named_facade(self, instance: Any = None, value: Any = None) -> None:
        self._validate_phone_number(instance, value)

    def _validate_phone_number(self, instance: Any = None, value: Any = None) -> None:
        if value is None:
            return
        if not isinstance(value, str):
            raise ValueError(f"{self.name} is not a valid {self.region} phone number")
        phonenumbers = self._phonenumbers
        try:
            parsed = phonenumbers.parse(value, self.region)
        except phonenumbers.NumberParseException as err:
            raise ValueError(
                f"{self.name} is not a valid {self.region} phone number"
            ) from err
        if not phonenumbers.is_valid_number_for_region(parsed, self.region):
            raise ValueError(f"{self.name} is not a valid {self.region} phone number")

_NOT_IN_URL = re.compile(r'[ "<>\\^`{|}]')


class URLValidator(StringValidator):
    """URL identity: scheme + host (stdlib ``urlparse``).

    Usage::

        site: str = URLValidator()
        repo: str = URLValidator(schemes=("https", "ssh"))

    ``https://example.com/path`` is accepted; ``example.com`` (no scheme)
    is rejected. Only ``http`` and ``https`` unless ``schemes=`` says
    otherwise. Spaces, control and invisible characters and
    ``" < > \\ ^ ` { | }`` are rejected. Stores the given string (not
    rewritten). No DNS lookup.

    This checks the form only. It does not make a URL safe for the server
    to fetch: the host may be private.
    """

    message = "Enter a web address like https://example.com."

    def __init__(self, schemes: Collection[str] = ("http", "https"), **kwargs: Any) -> None:
        if isinstance(schemes, str):
            raise TypeError("schemes expected a collection of names, got one str")
        self.schemes = frozenset(scheme.lower() for scheme in schemes)
        super().__init__(**kwargs)

    def _is_valid_url(self, value: str) -> bool:
        if not value.isprintable() or _NOT_IN_URL.search(value) is not None:
            return False
        try:
            parsed = urllib.parse.urlparse(value)
            parsed.port  # raises for a bad port
        except ValueError:
            return False
        return parsed.scheme in self.schemes and bool(parsed.hostname)

    def _validate_named_facade(self, instance: Any = None, value: Any = None) -> None:
        if value is None:
            return
        if not isinstance(value, str):
            raise ValueError(f"{self.name} is not a valid URL")
        if not self._is_valid_url(value):
            raise ValueError(f"{self.name} is not a valid URL")

_LABEL = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
_HOST = re.compile(rf"{_LABEL}(?:\.{_LABEL})*")
# A host that ends in a number is an IPv4 address to browsers and libc,
# also when it is short, one number or hex.
_ENDS_IN_NUMBER = re.compile(r"(?:.*\.)?(?:[0-9]+|0x[0-9a-f]*)")


class HostnameValidator(StringValidator):
    """DNS hostname identity (no scheme). Complements ``URLValidator``.

    Usage::

        host: str = HostnameValidator()

    ``API.Example.COM.`` → ``api.example.com``. IDN goes to punycode.
    IPv4 is rejected in every spelling (use ``IPv4Validator``). No DNS lookup.
    """

    @staticmethod
    def _is_valid_hostname(value: Any) -> bool:
        if not isinstance(value, str) or not (1 <= len(value) <= 253):
            return False
        if _ENDS_IN_NUMBER.fullmatch(value) is not None:
            return False
        return _HOST.fullmatch(value) is not None

    def _pre_validate(self, instance: Any, value: Any) -> Any:
        if isinstance(value, str):
            value = value.strip().rstrip(".").lower()
            try:
                value = value.encode("idna").decode("ascii")
            except UnicodeError:
                pass
        return super()._pre_validate(instance, value)

    def _validate_named_facade(self, instance: Any = None, value: Any = None) -> None:
        if value is None:
            return
        if not type(self)._is_valid_hostname(value):
            raise ValueError(f"{self.name} is not a valid hostname")
