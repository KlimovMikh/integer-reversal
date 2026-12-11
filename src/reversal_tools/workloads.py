import random

_LEAF_DIGITS = 128


def _parse(digits: str, start: int, stop: int, powers: dict[int, int]) -> int:
    if stop - start <= _LEAF_DIGITS:
        return int(digits[start:stop])
    middle = (start + stop) // 2
    width = stop - middle
    if width not in powers:
        powers[width] = 10**width
    return _parse(digits, start, middle, powers) * powers[width] + _parse(
        digits, middle, stop, powers
    )


def from_digits(digits: str) -> int:
    """Parse a digit string with a balanced tree, keeping leaf conversions small."""
    return _parse(digits, 0, len(digits), {}) if digits else 0


def cases(digits: int, count: int, seed: int, pattern: str = "mixed") -> list[tuple[int, int]]:
    if digits < 1 or count < 1:
        raise ValueError("digits and count must be positive")
    if pattern not in ("mixed", "random", "zeros", "nines"):
        raise ValueError("unknown workload pattern")
    rng = random.Random(seed)
    result = []
    for index in range(count):
        text = str(rng.randrange(1, 10)) + "".join(
            str(rng.randrange(10)) for _ in range(digits - 1)
        )
        if pattern == "zeros" or (pattern == "mixed" and index % 8 == 0):
            text = text[0] + "0" * (digits - 1)
        elif pattern == "nines" or (pattern == "mixed" and index % 8 == 1):
            text = "9" * digits
        sign = -1 if index % 2 else 1
        result.append((sign * from_digits(text), sign * from_digits(text[::-1])))
    return result
