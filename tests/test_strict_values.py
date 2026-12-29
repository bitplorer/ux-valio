# SPDX-License-Identifier: MIT
"""Values with a second spelling or a second meaning are refused, always as ``ValueError``."""

from decimal import Decimal

import pytest

from ux_valio import (
    DecimalValidator,
    EANValidator,
    EINValidator,
    HostnameValidator,
    IMEIValidator,
    IPAddressValidator,
    IPv6Validator,
    SSNValidator,
    URLValidator,
)


def _set(field, value):
    owner = type("Owner", (), {"__annotations__": {"x": str}, "x": field})()
    owner.x = value
    return owner.x


@pytest.mark.parametrize(
    "bound", ["min_value", "max_value", "gt", "lt", "eq", "multiple_of"]
)
@pytest.mark.parametrize("text", ["NaN", "-NaN", "sNaN", "Infinity", "-Infinity"])
def test_a_bounded_decimal_is_finite(bound, text):
    with pytest.raises(ValueError):
        _set(DecimalValidator(**{bound: Decimal(1)}), text)


def test_a_decimal_without_a_bound_may_be_anything():
    assert _set(DecimalValidator(), "Infinity") == Decimal("Infinity")


def test_a_decimal_too_large_for_multiple_of_is_a_value_error():
    with pytest.raises(ValueError):
        _set(DecimalValidator(multiple_of=Decimal(2)), "1E+100")


@pytest.mark.parametrize(
    "url",
    [
        "https://example.com",
        "HTTP://example.com:8080/a?b[]=c&d=%20#e",
        "https://user@example.com/it's(ok)",
        "https://[2001:db8::1]/",
        "https://example.com/caf\u00e9",
    ],
)
def test_url_accepts(url):
    assert _set(URLValidator(), url) == url


@pytest.mark.parametrize(
    "url",
    [
        "ftp://example.com/",
        "other://example.com/",
        "https:///path",
        "https://:80/",
        "https://example.com:99999/",
        "https://[::1/",
        " https://example.com/",
        *(f"https://example.com/a{char}b" for char in ' "<>\\^`{|}\t\n\x00\x7f\u00a0\u200b\u202e'),
    ],
)
def test_url_refuses(url):
    with pytest.raises(ValueError, match="x is not a valid URL"):
        _set(URLValidator(), url)


def test_url_schemes_are_a_choice_of_the_app():
    field = URLValidator(schemes=["SSH"])
    assert _set(field, "ssh://example.com/repo") == "ssh://example.com/repo"
    with pytest.raises(ValueError):
        _set(field, "https://example.com/")
    with pytest.raises(TypeError):
        URLValidator(schemes="https")


@pytest.mark.parametrize("host", ["1.2.3.4", "1.2", "12345", "0x1.2", "0x1F", "1.0x2", "01.2.3.4", "1.2.", "example.0x"])
def test_hostname_refuses_every_spelling_of_an_ip_address(host):
    with pytest.raises(ValueError):
        _set(HostnameValidator(), host)


@pytest.mark.parametrize("host", ["localhost", "db1", "1.example.com", "0x1.example", "0xg"])
def test_hostname_accepts_numbers_before_the_last_label(host):
    assert _set(HostnameValidator(), host) == host


@pytest.mark.parametrize("cls", [IPv6Validator, IPAddressValidator])
def test_ipv6_zone_has_plain_characters_only(cls):
    assert _set(cls(), "fe80::1%br-lan_0.1") == "fe80::1%br-lan_0.1"
    for zone in ("a b", "a<", "a\n", "\u00e9"):
        with pytest.raises(ValueError):
            _set(cls(), f"fe80::1%{zone}")


@pytest.mark.parametrize(
    "cls, value",
    [
        (SSNValidator, "123456789"),
        (EINValidator, "123456789"),
        (IMEIValidator, "490154203237518"),
        (EANValidator, "4006381333931"),
    ],
)
def test_ids_have_ascii_digits_only(cls, value):
    assert _set(cls(), value) == value
    with pytest.raises(ValueError):
        _set(cls(), "".join(chr(0x660 + int(char)) for char in value))
