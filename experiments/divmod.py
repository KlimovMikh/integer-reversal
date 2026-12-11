import sys
from importlib import import_module
from pathlib import Path

import pyperf

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from reversal.solutions import arithmetic
from reversal_tools.measurement import (
    DEFAULT_WARMUPS,
    measurement_output,
    validate,
    validate_results,
)
from reversal_tools.workloads import cases

SIZES = (10, 20, 100, 1000)
INPUTS, SEED = 16, 1729


def arithmetic_separate(value: int, /) -> int:
    if type(value) is not int:
        raise TypeError("expected an exact built-in int")
    sign = -1 if value < 0 else 1
    remaining = abs(value)
    result = 0
    while remaining:
        digit = remaining % 10
        remaining = remaining // 10
        result = result * 10 + digit
    return sign * result


def main() -> None:
    runner = pyperf.Runner(
        processes=3,
        values=5,
        warmups=DEFAULT_WARMUPS.get(sys.implementation.name, 3),
        min_time=0.02,
        program_args=(str(Path(__file__).resolve()),),
    )
    args = runner.argparser.parse_args()
    output = (
        None
        if args.worker
        else (Path(args.output) if args.output else Path(__file__).with_suffix("") / "current.json")
    )
    with measurement_output(output) as pending:
        argv = sys.argv[1:]
        if pending is not None:
            argv = [*argv, "--output", str(pending)]
        runner.parse_args(argv)
        for digits in SIZES:
            workload = [(0, 0), *cases(digits, INPUTS, SEED)]
            for name, solution in (("divmod", arithmetic), ("separate", arithmetic_separate)):
                validate(solution, workload)
                runner.timeit(
                    f"{name}/{digits}",
                    stmt="for i, value in enumerate(inputs): outputs[i] = solution(value)",
                    teardown="validate_results(outputs, expected)",
                    globals={
                        "solution": solution,
                        "inputs": [n for n, _ in workload],
                        "outputs": [0] * len(workload),
                        "expected": [expected for _, expected in workload],
                        "validate_results": validate_results,
                    },
                    inner_loops=len(workload),
                    metadata={"digits": digits, "seed": SEED, "pattern": "mixed plus zero"},
                )
    if output is not None:
        render(output)


def render(output: Path) -> None:
    suite = pyperf.BenchmarkSuite.load(str(output))
    Figure = import_module("matplotlib.figure").Figure
    FigureCanvasAgg = import_module("matplotlib.backends.backend_agg").FigureCanvasAgg
    figure = Figure(figsize=(7, 4))
    FigureCanvasAgg(figure)
    axis = figure.subplots()
    ratios = [
        suite.get_benchmark(f"separate/{digits}").median()
        / suite.get_benchmark(f"divmod/{digits}").median()
        for digits in SIZES
    ]
    axis.plot(SIZES, ratios, marker="o")
    axis.axhline(1, color="gray", linestyle="--")
    axis.set(
        xscale="log",
        xlabel="Decimal digits",
        ylabel="Separate // and % time / divmod time",
        title="Above 1: divmod is faster; below 1: separate is faster",
    )
    axis.grid(alpha=0.2)
    figure.tight_layout()
    figure.savefig(output.with_suffix(".png"), dpi=160)
    print("\nDigits   Separate / divmod (ratio of medians)")
    for digits, ratio in zip(SIZES, ratios, strict=True):
        print(f"{digits:6}   {ratio:.3f}")
    print(f"Raw measurements: {output}; plot: {output.with_suffix('.png')}")


if __name__ == "__main__":
    main()
