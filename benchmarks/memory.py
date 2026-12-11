import argparse
import gc
import json
import pickle
import subprocess
import sys
from pathlib import Path

import pyperf

from reversal.solutions import _gmp
from reversal_tools.discovery import available_solutions, dependency, load_solution
from reversal_tools.measurement import (
    measurement_output,
    peak_rss_bytes,
    peak_rss_source,
    positive_int,
    provenance,
    validate_results,
    workload_options,
)
from reversal_tools.workloads import cases


def worker(args: argparse.Namespace) -> None:
    workload = pickle.load(sys.stdin.buffer)
    spec = args.solution[0]
    solution = load_solution(spec)
    backend = dependency(spec)
    if backend:
        _gmp()
    validate_results([solution(12)], [21])
    metadata = provenance(spec, args.sizes[0], args, __file__)
    outputs = [0] * len(workload)
    gc.collect()
    setup = peak_rss_bytes()
    for index, (value, _) in enumerate(workload):
        outputs[index] = solution(value)
    peak = peak_rss_bytes()
    validate_results(outputs, [expected for _, expected in workload])
    print(
        json.dumps(
            {
                "peak": peak,
                "metadata": {
                    **metadata,
                    "setup_peak_bytes": setup,
                    "peak_growth_bytes": peak - setup,
                    "protocol": "cold-process-prebuilt-inputs-v3",
                    "rss_source": peak_rss_source(),
                    "unit": "byte",
                },
            }
        )
    )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Measure fresh-process peak RSS for integer reversal solutions."
    )
    workload_options(parser, inputs=4)
    parser.add_argument("--processes", type=positive_int, default=5)
    parser.add_argument("--timeout", type=positive_int, default=180)
    parser.add_argument("-o", "--output", type=Path)
    parser.add_argument("--worker", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.worker:
        worker(args)
        return
    if args.output is None:
        parser.error("--output is required")
    benchmarks = []
    for spec in available_solutions(args.solution):
        for digits in sorted(set(args.sizes)):
            payload = pickle.dumps(cases(digits, args.inputs, args.seed, args.pattern), protocol=5)
            runs = []
            for _ in range(args.processes):
                result = subprocess.run(
                    [
                        sys.executable,
                        "-m",
                        "benchmarks.memory",
                        "--worker",
                        "--solution",
                        spec,
                        "--sizes",
                        str(digits),
                        "--inputs",
                        str(args.inputs),
                        "--seed",
                        str(args.seed),
                        "--pattern",
                        args.pattern,
                    ],
                    input=payload,
                    capture_output=True,
                    check=False,
                    timeout=args.timeout,
                )
                if result.returncode:
                    sys.stderr.write(result.stderr.decode(errors="replace"))
                    raise RuntimeError(f"memory worker exited with status {result.returncode}")
                data = json.loads(result.stdout)
                runs.append(
                    pyperf.Run(
                        [data["peak"]],
                        metadata={**data["metadata"], "name": f"{spec}/{digits}"},
                        collect_metadata=False,
                    )
                )
            benchmarks.append(pyperf.Benchmark(runs))
            print(f"{spec}/{digits}: {benchmarks[-1].median() / 2**20:.2f} MiB", flush=True)
    with measurement_output(args.output) as pending:
        pyperf.BenchmarkSuite(benchmarks).dump(str(pending))


if __name__ == "__main__":
    main()
