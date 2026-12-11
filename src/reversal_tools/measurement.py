import argparse
import hashlib
import inspect
import sys
from collections.abc import Generator
from contextlib import contextmanager
from importlib import import_module
from importlib.metadata import version
from pathlib import Path
from tempfile import TemporaryDirectory

from reversal import Reversal, solutions, tuned
from reversal.solutions import _gmp
from reversal_tools.discovery import dependency
from reversal_tools.workloads import cases

DEFAULT_SIZES = (1, 10, 100, 1000, 5000)
DEFAULT_WARMUPS = {"cpython": 3, "pypy": 12, "graalpy": 40}


def positive_int(text: str) -> int:
    value = int(text)
    if value < 1:
        raise argparse.ArgumentTypeError("must be positive")
    return value


def workload_options(parser: argparse.ArgumentParser, inputs: int = 32) -> None:
    parser.add_argument(
        "--solution",
        action="append",
        help="solution name or base (standalone solutions); repeat to compare (default: all)",
    )
    parser.add_argument("--sizes", nargs="+", type=positive_int, default=list(DEFAULT_SIZES))
    parser.add_argument("--inputs", type=positive_int, default=inputs)
    parser.add_argument("--seed", type=int, default=1729)
    parser.add_argument("--pattern", choices=["mixed", "random", "zeros", "nines"], default="mixed")


def provenance(spec: str, digits: int, args: argparse.Namespace, runner: str) -> dict:
    metadata = {
        "solution": spec,
        "digits": digits,
        "inputs": args.inputs,
        "seed": args.seed,
        "pattern": args.pattern,
        "vm": sys.implementation.name,
        "python_version": " ".join(sys.version.split()),
        "int_max_str_digits": sys.get_int_max_str_digits(),
        "workload_sha256": hashlib.sha256(Path(inspect.getfile(cases)).read_bytes()).hexdigest(),
    }
    for name, path in {
        "solutions": inspect.getfile(solutions),
        "tuned": inspect.getfile(tuned),
        "measurement": __file__,
        "runner": runner,
    }.items():
        metadata[f"{name}_sha256"] = hashlib.sha256(Path(path).read_bytes()).hexdigest()
    metadata["pyperf_version"] = version("pyperf")
    if dependency(spec):
        metadata["gmpy2_version"] = _gmp().version()
        metadata["gmp_version"] = _gmp().mp_version()
    return metadata


@contextmanager
def measurement_output(output: Path | None) -> Generator[Path | None]:
    """Publish a complete measurement with a same-filesystem atomic replacement."""
    if output is None:
        yield None
        return
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".measurement-", dir=output.parent) as directory:
        pending = Path(directory) / output.name
        yield pending
        pending.replace(output)


def peak_rss_bytes() -> int:
    """Peak resident set size of the current process image, in bytes.

    On Linux this reads VmHWM: getrusage's ru_maxrss is preserved across execve, so
    a fresh worker would report at least its parent's peak at spawn time.
    """
    if sys.platform == "linux":
        with open("/proc/self/status", encoding="ascii") as status:
            for line in status:
                if line.startswith("VmHWM:"):
                    return int(line.split()[1]) * 1024
        raise RuntimeError("VmHWM is missing from /proc/self/status")
    if sys.platform == "darwin":
        # Unix-only module, so it is not imported where the terminal tools load this file.
        resource = import_module("resource")
        return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss  # bytes on macOS
    raise RuntimeError("peak RSS is only supported on macOS and Linux")


def peak_rss_source() -> str:
    return "VmHWM" if sys.platform == "linux" else "ru_maxrss"


def validate(solution: Reversal, workload: list[tuple[int, int]]) -> None:
    for value, expected in workload:
        actual = solution(value)
        if type(actual) is not int or actual != expected:
            raise ValueError("solution failed correctness validation")


def validate_results(outputs: list[int], expected: list[int]) -> None:
    if outputs != expected or any(type(value) is not int for value in outputs):
        raise ValueError("measured results failed correctness validation")
