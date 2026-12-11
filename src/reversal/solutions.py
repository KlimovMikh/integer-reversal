import sys
from decimal import Decimal
from functools import cache
from importlib import import_module
from types import ModuleType

GMP_SUPPORTED = sys.implementation.name != "graalpy"
_CHUNK_BASE = 10**9


def arithmetic(value: int, /) -> int:
    if type(value) is not int:
        raise TypeError("expected an exact built-in int")
    sign = -1 if value < 0 else 1
    remaining = abs(value)
    result = 0
    while remaining:
        remaining, digit = divmod(remaining, 10)
        result = result * 10 + digit
    return sign * result


def chunked(value: int, /) -> int:
    """Reverse nine-digit blocks without hitting Python's int/string digit limit."""
    if type(value) is not int:
        raise TypeError("expected an exact built-in int")
    sign = -1 if value < 0 else 1
    remaining = abs(value)
    result = 0
    while remaining >= _CHUNK_BASE:
        remaining, block = divmod(remaining, _CHUNK_BASE)
        result = result * _CHUNK_BASE + int(f"{block:09d}"[::-1])
    if remaining:
        digits = str(remaining)
        result = result * 10 ** len(digits) + int(digits[::-1])
    return sign * result


def slicing(value: int, /) -> int:
    """Use native decimal conversion and slicing, with an exact unbounded fallback."""
    if type(value) is not int:
        raise TypeError("expected an exact built-in int")
    if -10 < value < 10:
        return value
    magnitude = abs(value)
    try:
        result = int(str(magnitude)[::-1])
    except ValueError:
        # _pydecimal on some VMs still hits the int/string limit.
        try:
            result = int(Decimal(str(Decimal(magnitude))[::-1]))
        except ValueError:
            return chunked(value)
    return -result if value < 0 else result


@cache
def _gmp() -> ModuleType:
    if not GMP_SUPPORTED:
        raise ImportError("gmpy2 is unsupported on GraalPy in this study")
    try:
        return import_module("gmpy2")
    except ModuleNotFoundError as error:
        if error.name != "gmpy2":
            raise
        raise ImportError("GMP solutions require the gmp extra: uv sync --extra gmp") from error


def gmp_slicing(value: int, /) -> int:
    """Include both Python int/mpz conversions in the int-to-int operation."""
    if type(value) is not int:
        raise TypeError("expected an exact built-in int")
    if -10 < value < 10:
        return value
    magnitude = _gmp().mpz(abs(value))
    reversed_value = _gmp().mpz(magnitude.digits(10)[::-1], 10)
    result = int(reversed_value)
    return -result if value < 0 else result


def gmp_bytes(value: int, /) -> int:
    """Use binary bytes for both Python/GMP conversions, retaining decimal reversal."""
    if type(value) is not int:
        raise TypeError("expected an exact built-in int")
    if -10 < value < 10:
        return value
    magnitude = abs(value)
    magnitude = _gmp().mpz.from_bytes(
        magnitude.to_bytes((magnitude.bit_length() + 7) // 8, "little"), "little"
    )
    reversed_value = _gmp().mpz(magnitude.digits(10)[::-1], 10)
    result = int.from_bytes(
        reversed_value.to_bytes((reversed_value.bit_length() + 7) // 8, "little"), "little"
    )
    return -result if value < 0 else result
