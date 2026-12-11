import json
import sys
import time

from reversal_tools.discovery import load_solution
from reversal_tools.workloads import cases


def main() -> None:
    solution = load_solution(sys.argv[1])
    scale = int(sys.argv[2]) if len(sys.argv) > 2 else 1
    workload = cases(128, 10_000 * scale, 1729) + cases(5001, 24 * scale, 1730)
    workload += cases(20_000, 2 * scale, 1731, "random")
    start = time.perf_counter()
    for value, expected in workload:
        actual = solution(value)
        if type(actual) is not int or actual != expected:
            raise AssertionError("stress contract violation")
    elapsed = time.perf_counter() - start
    print(json.dumps({"seconds": elapsed, "calls": len(workload)}))


if __name__ == "__main__":
    main()
