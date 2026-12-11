import sys
from decimal import Decimal, localcontext
from fractions import Fraction
from typing import Any

import pytest

from reversal import Reversal
from reversal_tools.workloads import cases


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (0, 0),
        (-1, -1),
        (9, 9),
        (-120, -21),
        (123, 321),
        (1002, 2001),
        (1221, 1221),
        (1_000_000_000, 1),
    ],
)
def test_examples(solution: Reversal, value: int, expected: int) -> None:
    result = solution(value)
    assert type(result) is int
    assert result == expected


class IntSubclass(int):
    pass


class IntLike:
    def __int__(self) -> int:
        return 123

    def __index__(self) -> int:
        return 123


@pytest.mark.parametrize(
    "value",
    [
        True,
        False,
        None,
        1.0,
        float("nan"),
        float("inf"),
        "123",
        b"123",
        [],
        {},
        (),
        set(),
        object(),
        Decimal(123),
        Fraction(123),
        IntSubclass(123),
        IntLike(),
    ],
)
def test_rejects_non_int(solution: Reversal, value: Any) -> None:
    with pytest.raises(TypeError):
        solution(value)


def test_boundaries_and_environment(solution: Reversal) -> None:
    """One shared corpus for blocks, recursion, bytes, dispatch, and digit limits."""
    values = [0, 199, 991, 120000, 10**10000]
    for bits in (8, 16, 30, 31, 32, 63, 64, 65, 128, 256, 900, 1024):
        values.extend((1 << bits) + offset for offset in (-1, 0, 1))
    widths = (
        9,
        18,
        19,
        20,
        21,
        22,
        23,
        127,
        128,
        129,
        255,
        256,
        257,
        271,
        272,
        639,
        640,
        641,
        767,
        768,
        769,
        999,
        1000,
        1001,
        1399,
        1400,
        1401,
        4300,
        4301,
        5001,
    )
    workload = []
    for width in widths:
        workload.extend(cases(width, 2, 1731, "random"))
        # A low field beginning with zeros and a trailing zero.
        values.append(10 ** (width - 1) + 20)
    for width in (20, 21, 768, 1000, 1400):
        values.extend(10**width + offset for offset in (-1, 0, 1))
    for value in values:
        remaining, expected = value, 0
        while remaining:
            remaining, digit = divmod(remaining, 10)
            expected = expected * 10 + digit
        workload.append((value, expected))
    previous_limit = sys.get_int_max_str_digits()
    try:
        for limit in (4300, 640):
            sys.set_int_max_str_digits(limit)
            with localcontext() as context:
                context.prec = 2
                original_context = context.copy()
                for value, expected in workload:
                    for sign in (-1, 1):
                        result = solution(sign * value)
                        assert type(result) is int
                        assert result == sign * expected, "boundary reversal mismatch"
                for field in (
                    "prec",
                    "rounding",
                    "Emin",
                    "Emax",
                    "capitals",
                    "clamp",
                    "flags",
                    "traps",
                ):
                    assert getattr(context, field) == getattr(original_context, field), field
                assert sys.get_int_max_str_digits() == limit
    finally:
        sys.set_int_max_str_digits(previous_limit)
