import random
import sys
from pathlib import Path

import pyperf

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from reversal.tuned import reverse
from reversal_tools.measurement import DEFAULT_WARMUPS
from reversal_tools.workloads import cases

SIZES = [10, 100, 1000, 5000]
INPUTS, SEED = 8, 1729
PROCESSES, VALUES, MIN_TIME = 5, 8, 0.03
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
    if not args.worker:
        print(sys.version)
        print(f"Sizes: {SIZES}; {INPUTS} random inputs each; seed {SEED}", flush=True)
    grouped = [pair for size in SIZES for pair in cases(size, INPUTS, SEED, "random")]
    shuffled = grouped.copy()
    random.Random(SEED).shuffle(shuffled)
    for order, workload in (("grouped", grouped), ("shuffled", shuffled)):
        inputs, expected = zip(*workload, strict=True)
        assert all(type(reverse(n)) is int and reverse(n) == result for n, result in workload)
        runner.timeit(
            order,
            stmt="for i, n in enumerate(inputs): outputs[i] = reverse(n)",
            teardown="assert outputs == list(expected) and all(type(n) is int for n in outputs)",
            globals=dict(
                reverse=reverse, inputs=inputs, outputs=[0] * len(inputs), expected=expected
            ),
            inner_loops=len(inputs),
        )


if __name__ == "__main__":
    main()
