from typing import Protocol


class Reversal(Protocol):
    """Reverse decimal digits, preserving sign and discarding trailing input zeros.

    Accept and return exact built-in ints; reject other types (including bool and
    int subclasses) with TypeError. Zero maps to zero. There is no fixed input
    size limit. Do not change the caller's int/string conversion limit or Decimal
    context. Examples: 123 -> 321, -120 -> -21, 1002 -> 2001.
    """

    def __call__(self, value: int, /) -> int: ...
