import sys
from importlib.util import find_spec
from pathlib import Path

import pyperf

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from reversal.solutions import GMP_SUPPORTED, _gmp
from reversal_tools.measurement import DEFAULT_WARMUPS
from reversal_tools.workloads import cases

DIGITS = 5000
PROCESSES, VALUES, MIN_TIME = 3, 5, 0.02
WARMUPS = DEFAULT_WARMUPS[sys.implementation.name]


def main():
    runner = pyperf.Runner(
        processes=PROCESSES,
        values=VALUES,
        warmups=WARMUPS,
        min_time=MIN_TIME,
        program_args=(str(Path(__file__).resolve()),),
    )
    args = runner.parse_args()
    n, expected = cases(DIGITS, 1, 1729, "random")[0]
    original_limit = sys.get_int_max_str_digits()
    try:
        str(n)
    except ValueError:
        native_status = "ValueError"
    else:
        native_status = "ok"
    if not args.worker:
        print(sys.version)
        print(f"{DIGITS} digits; original limit {original_limit}: {native_status}", flush=True)
        print("Native timings below use an unlimited conversion setting.", flush=True)
    sys.set_int_max_str_digits(0)
    text = str(n)
    reversed_text = text[::-1]
    data = n.to_bytes((n.bit_length() + 7) // 8, "little")
    stages = {
        "int_to_decimal": ("str(n)", text),
        "reverse_text": ("text[::-1]", reversed_text),
        "decimal_to_int": ("int(reversed_text)", expected),
        "int_to_bytes": ('n.to_bytes((n.bit_length() + 7) // 8, "little")', data),
        "bytes_to_int": ('int.from_bytes(data, "little")', n),
    }
    scope = dict(n=n, text=text, reversed_text=reversed_text, data=data)
    if GMP_SUPPORTED and find_spec("gmpy2"):
        mpz = _gmp().mpz
        z = mpz(n)
        scope.update(mpz=mpz, z=z)
        stages.update(
            {
                "int_to_mpz": ("mpz(n)", z),
                "bytes_to_mpz": ('mpz.from_bytes(data, "little")', z),
                "mpz_to_decimal": ("z.digits(10)", text),
                "decimal_to_mpz": ("mpz(reversed_text, 10)", mpz(expected)),
                "mpz_to_int": ("int(z)", n),
                "mpz_to_bytes": ('z.to_bytes((z.bit_length() + 7) // 8, "little")', data),
            }
        )
    elif not args.worker:
        print("GMP stages skipped: unavailable or unsupported on this VM.", flush=True)
    for name, (expression, expected_result) in stages.items():
        assert eval(expression, scope) == expected_result
        runner.timeit(
            name,
            stmt=expression,
            globals=scope,
            metadata={
                "digits": DIGITS,
                "original_digit_limit": original_limit,
                "native_conversion_at_original_limit": native_status,
                "measurement_digit_limit": 0,
            },
        )


if __name__ == "__main__":
    main()
