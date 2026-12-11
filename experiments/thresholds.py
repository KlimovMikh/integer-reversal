import sys
from pathlib import Path

import pyperf

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from reversal import solutions, tuned
from reversal_tools.measurement import DEFAULT_WARMUPS
from reversal_tools.workloads import cases

VM = sys.implementation.name
GRIDS = {
    "cpython": [([240, 256, 264, 272, 280, 288, 304], [solutions.slicing, solutions.gmp_slicing])],
    "pypy": [
        ([18, 19, 20, 21, 22], [solutions.arithmetic, solutions.slicing]),
        ([1250, 1350, 1400, 1450, 1500], [solutions.slicing, solutions.gmp_bytes]),
    ],
    "graalpy": [
        ([20, 21, 22, 23, 24], [solutions.arithmetic, solutions.slicing]),
        ([640, 704, 768, 832, 896, 1000], [solutions.slicing, tuned._divide_slicing]),
    ],
}
SEEDS, INPUTS = [1729, 92734], 4
PROCESSES, VALUES, MIN_TIME = 3, 5, 0.02
WARMUPS = DEFAULT_WARMUPS[VM]
EXTENDED_GRAAL_SIZES = [896, 960, 1000, 1250]


def worker_arguments(command, args):
    if args.extended_graal:
        command.append("--extended-graal")


def main():
    runner = pyperf.Runner(
        processes=PROCESSES,
        values=VALUES,
        warmups=WARMUPS,
        min_time=MIN_TIME,
        program_args=(str(Path(__file__).resolve()),),
        add_cmdline_args=worker_arguments,
    )
    runner.argparser.add_argument(
        "--extended-graal",
        action="store_true",
        help="report's extra GraalPy grid: 896/960/1000/1250 digits, 60 warmups, 0.03 s samples",
    )
    if runner.argparser.parse_args().extended_graal:
        if VM != "graalpy":
            runner.argparser.error("--extended-graal requires GraalPy")
        runner.argparser.set_defaults(warmups=60, min_time=0.03)
    args = runner.parse_args()
    if not args.worker:
        print(sys.version)
        print("Compare candidates within each size and seed; no automatic retuning.", flush=True)
    grids = (
        [(EXTENDED_GRAAL_SIZES, [solutions.slicing, tuned._divide_slicing])]
        if args.extended_graal
        else GRIDS[VM]
    )
    for sizes, candidates in grids:
        for seed in SEEDS:
            for digits in sizes:
                workload = cases(digits, INPUTS, seed, "random")
                inputs, expected = zip(*workload, strict=True)
                for solution in candidates if args.extended_graal else [*candidates, tuned.reverse]:
                    assert all(solution(n) == result for n, result in workload)
                    runner.timeit(
                        f"{digits} digits / seed {seed} / {solution.__name__}",
                        stmt="for i, n in enumerate(inputs): outputs[i] = solution(n)",
                        teardown=(
                            "assert outputs == list(expected) "
                            "and all(type(n) is int for n in outputs)"
                        ),
                        globals=dict(
                            solution=solution,
                            inputs=inputs,
                            expected=expected,
                            outputs=[0] * len(inputs),
                        ),
                        inner_loops=len(inputs),
                    )


if __name__ == "__main__":
    main()
