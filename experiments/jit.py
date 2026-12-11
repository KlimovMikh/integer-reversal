import argparse
import os
import subprocess
import sys
from pathlib import Path
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from reversal.solutions import arithmetic
from reversal_tools.workloads import cases

DIGITS, BATCHES, CALLS = 18, 20, 10000
REPEATS = 3


def worker():
    workload = cases(DIGITS, 32, 1729, "random")
    print("batch     microseconds/call (includes loop and correctness checks)")
    for batch in range(BATCHES):
        start = perf_counter()
        for i in range(CALLS):
            n, expected = workload[i % len(workload)]
            result = arithmetic(n)
            assert type(result) is int and result == expected
        print(f"{batch + 1:5}     {(perf_counter() - start) * 1e6 / CALLS:.4f}")


def main():
    if sys.argv[1:] == ["worker"]:
        worker()
        return
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=Path(__file__).with_suffix(""))
    args = parser.parse_args()
    vm = sys.implementation.name
    print(sys.version)
    print(f"Arithmetic; {DIGITS} digits; {CALLS} calls per batch", flush=True)
    if vm not in ("pypy", "graalpy"):
        print("JIT comparison targets PyPy/GraalPy; showing the current VM baseline.")
    flags = {
        "on": [],
        "off": ["--jit", "off"]
        if vm == "pypy"
        else ["--experimental-options", "--engine.Compilation=false"],
        "trace": []
        if vm == "pypy"
        else ["--experimental-options", "--engine.TraceCompilation=true"],
    }
    if vm not in ("pypy", "graalpy"):
        flags = {"baseline": []}
    directory = args.output.resolve()
    directory.mkdir(parents=True, exist_ok=True)
    for repeat in range(1, REPEATS + 1):
        trace = directory / f"{vm}-trace-{repeat}.log"
        for mode, options in flags.items():
            env = os.environ.copy()
            env.pop("PYPYLOG", None)
            if mode == "trace" and vm == "pypy":
                trace.unlink(missing_ok=True)
                env["PYPYLOG"] = f"jit-log-opt,jit-summary:{trace}"
            result = subprocess.run(
                [sys.executable, *options, str(Path(__file__).resolve()), "worker"],
                env=env,
                capture_output=True,
                text=True,
            )
            if mode == "trace" and vm == "graalpy":
                trace.write_text(result.stderr)
            elif result.stderr:
                print(result.stderr, file=sys.stderr)
            result.check_returncode()
            (directory / f"{vm}-{mode}-{repeat}.txt").write_text(result.stdout)
            print(f"\n{mode}, process {repeat}/{REPEATS}\n{result.stdout}", flush=True)
    print(f"Results: {directory} (trace timings include logging overhead)")


if __name__ == "__main__":
    main()
