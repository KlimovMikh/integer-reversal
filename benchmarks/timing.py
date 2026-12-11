import argparse
import sys
from pathlib import Path

import pyperf

from reversal_tools.discovery import available_solutions, load_solution
from reversal_tools.measurement import (
    DEFAULT_WARMUPS,
    measurement_output,
    provenance,
    validate,
    validate_results,
    workload_options,
)
from reversal_tools.workloads import cases


def worker_arguments(command: list[str], args: argparse.Namespace) -> None:
    for spec in args.solution or []:
        command.extend(["--solution", spec])
    command.extend(["--sizes", *map(str, args.sizes)])
    command.extend(["--inputs", str(args.inputs), "--seed", str(args.seed)])
    if getattr(args, "pattern", "mixed") != "mixed":
        command.extend(["--pattern", args.pattern])


def main() -> None:
    runner = pyperf.Runner(
        processes=3,
        values=5,
        warmups=DEFAULT_WARMUPS.get(sys.implementation.name, 3),
        min_time=0.03,
        program_args=("-m", "benchmarks.timing"),
        add_cmdline_args=worker_arguments,
    )
    parser = runner.argparser
    workload_options(parser)
    parser.set_defaults(timeout=120, inherit_environ=["PYTHONPATH", "PYTHONINTMAXSTRDIGITS"])
    args = parser.parse_args()
    output = Path(args.output) if not args.worker and args.output else None
    with measurement_output(output) as pending:
        argv = sys.argv[1:]
        if pending is not None:
            argv = [*argv, "--output", str(pending)]
        args = runner.parse_args(argv)
        for spec in available_solutions(args.solution, announce=not args.worker):
            solution = load_solution(spec)
            for digits in sorted(set(args.sizes)):
                workload = cases(digits, args.inputs, args.seed, args.pattern)
                runner.timeit(
                    f"{spec}/{digits}",
                    stmt="for index, value in enumerate(inputs): outputs[index] = solution(value)",
                    setup="validate(solution, workload)",
                    teardown="validate_results(outputs, expected)",
                    globals={
                        "solution": solution,
                        "inputs": [value for value, _ in workload],
                        "validate": validate,
                        "workload": workload,
                        "outputs": [0] * args.inputs,
                        "expected": [expected for _, expected in workload],
                        "validate_results": validate_results,
                    },
                    inner_loops=args.inputs,
                    metadata={
                        **provenance(spec, digits, args, __file__),
                        "result_consumption": "store in preallocated list; validate outside timer",
                    },
                )


if __name__ == "__main__":
    main()
