import sys

from reversal.solutions import _gmp

_CPYTHON_NATIVE_BITS = 900
_PYPY_NATIVE_MAX = 10**1400
_PYPY_ARITHMETIC_MAX = 10**20 - 1
_GRAAL_ARITHMETIC_MAX = 10**21 - 1
_GRAAL_NATIVE_MAX = 10**768
_LEAF_DIGITS = 128


def cpython(value: int, /) -> int:
    """Use native slicing then GMP; gmpy2 is required for the full input domain."""
    if type(value) is not int:
        raise TypeError("expected an exact built-in int type")
    if -10 < value < 10:
        return value
    magnitude = abs(value)
    if magnitude.bit_length() <= _CPYTHON_NATIVE_BITS:
        # About 271 digits, below the minimum supported conversion limit of 640.
        result = int(str(magnitude)[::-1])
    else:
        _mpz = _gmp().mpz
        result = int(_mpz(_mpz(magnitude).digits(10)[::-1], 10))
    return -result if value < 0 else result


def pypy(value: int, /) -> int:
    """Use arithmetic, slicing, then GMP; gmpy2 is required for the full input domain."""
    if type(value) is not int:
        raise TypeError("expected an exact built-in int")
    if -10 < value < 10:
        return value
    magnitude = abs(value)
    if magnitude <= _PYPY_ARITHMETIC_MAX:
        result = 0
        while magnitude:
            magnitude, digit = divmod(magnitude, 10)
            result = result * 10 + digit
        return -result if value < 0 else result
    if magnitude < _PYPY_NATIVE_MAX:
        try:
            result = int(str(magnitude)[::-1])
        except ValueError:
            pass
        else:
            return -result if value < 0 else result
    _mpz = _gmp().mpz
    converted = _mpz.from_bytes(
        magnitude.to_bytes((magnitude.bit_length() + 7) // 8, "little"), "little"
    )
    reversed_value = _mpz(converted.digits(10)[::-1], 10)
    result = int.from_bytes(
        reversed_value.to_bytes((reversed_value.bit_length() + 7) // 8, "little"), "little"
    )
    return -result if value < 0 else result


def _reverse(number: int, digits: int, powers: dict[int, int]) -> int:
    if not number:
        return 0
    if digits <= _LEAF_DIGITS:
        return int(str(number).zfill(digits)[::-1])
    low_width = digits // 2
    high_width = digits - low_width
    power = powers.get(low_width)
    if power is None:
        power = powers[low_width] = 10**low_width
    high, low = divmod(number, power)
    high_power = power if low_width == high_width else power * 10
    return _reverse(low, low_width, powers) * high_power + _reverse(high, high_width, powers)


def _divide_slicing(value: int, /) -> int:
    """Split decimal fields recursively, retaining their widths (including zeros)."""
    if type(value) is not int:
        raise TypeError("expected an exact built-in int")
    if -10 < value < 10:
        return value
    magnitude = abs(value)
    # 30103/100000 approximates log10(2); comparisons below correct the estimate.
    width = ((magnitude.bit_length() - 1) * 30103) // 100_000 + 1
    power = 10**width
    while magnitude >= power:
        power *= 10
        width += 1
    while magnitude < power // 10:
        power //= 10
        width -= 1
    result = _reverse(magnitude, width, {})
    return -result if value < 0 else result


def graalpy(value: int, /) -> int:
    """Use small arithmetic, native slicing, then balanced splitting without GMP."""
    if type(value) is not int:
        raise TypeError("expected an exact built-in int")
    if -10 < value < 10:
        return value
    magnitude = abs(value)
    if magnitude <= _GRAAL_ARITHMETIC_MAX:
        result = 0
        while magnitude:
            magnitude, digit = divmod(magnitude, 10)
            result = result * 10 + digit
        return -result if value < 0 else result
    if magnitude < _GRAAL_NATIVE_MAX:
        try:
            result = int(str(magnitude)[::-1])
        except ValueError:
            pass
        else:
            return -result if value < 0 else result
    return _divide_slicing(value)


reverse = {"cpython": cpython, "pypy": pypy, "graalpy": graalpy}[sys.implementation.name]
