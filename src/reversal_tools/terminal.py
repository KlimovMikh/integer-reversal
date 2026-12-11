import argparse
import os
import shlex
import signal
import subprocess
import sys
from contextlib import ExitStack
from datetime import datetime
from importlib import import_module
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from reversal_tools.discovery import select_solutions, solution_catalog
from reversal_tools.measurement import DEFAULT_SIZES, positive_int

VMS = ("cpython", "pypy", "graalpy")
METRICS = ("time", "memory")
DEFAULT_JOB_TIMEOUT = 600
PROBE_TIMEOUT = 30


def checkout() -> Path | None:
    for path in (Path(__file__).resolve().parents[2], Path.cwd(), *Path.cwd().parents):
        if (path / "src/reversal/solutions.py").is_file() and (path / "tests").is_dir():
            return path
    return None


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(
        description="Run integer reversal tests, benchmarks, and reports."
    )
    commands = root.add_subparsers(dest="command", required=True)
    for name in ("test", "bench"):
        sub = commands.add_parser(name)
        sub.add_argument("--vm", nargs="+", choices=("current", "all", *VMS), default=["current"])
        sub.add_argument("--python", action="append", default=[], metavar="VM=PATH")
        sub.add_argument(
            "--timeout",
            type=positive_int,
            default=DEFAULT_JOB_TIMEOUT,
            help=f"seconds per job (default: {DEFAULT_JOB_TIMEOUT})",
        )
        sub.add_argument(
            "--solution",
            action="append",
            metavar="NAME",
            help="solution name or base (all standalone solutions); repeat to select; default: all",
        )
        if name == "test":
            sub.add_argument("--stress", action="store_true", help="include large stress workloads")
        else:
            sub.add_argument("--metrics", nargs="+", choices=METRICS, default=list(METRICS))
            sub.add_argument("--sizes", nargs="+", type=positive_int, default=list(DEFAULT_SIZES))
            sub.add_argument("--inputs", type=positive_int, help="inputs per size (runner default)")
            sub.add_argument("--seed", type=int, help="input seed (runner default: 1729)")
            sub.add_argument("--pattern", choices=("mixed", "random", "zeros", "nines"))
            sub.add_argument("--processes", type=positive_int, help="workers per measurement")
            sub.add_argument(
                "--output",
                type=Path,
                help="results directory; replaces previous generated run artifacts",
            )
            sub.add_argument(
                "--quick", action="store_true", help="smoke measurement, not performance evidence"
            )
            sub.add_argument("--plot", action="store_true", help="also save comparison.png")
    sub = commands.add_parser("report")
    sub.add_argument("results", nargs="+", type=Path, help="result directories or JSON files")
    sub.add_argument("--plot", type=Path, help="save PNG or SVG")
    commands.add_parser("list", help="list all solution names")
    return root


def menu() -> list[str] | None:
    print(
        "\nInteger reversal\n  1  Test solutions\n  2  Benchmark solutions\n"
        "  3  Report results\n  4  List solutions\n  q  Quit"
    )
    choice = input("Choose [1]: ").strip() or "1"
    if choice == "q":
        return None
    if choice == "4":
        return ["list"]
    if choice == "3":
        args = ["report", *shlex.split(input("Result directories or JSON files: "))]
        if plot := input("Save chart to PNG/SVG (blank to skip): ").strip():
            args += ["--plot", plot]
        return args
    if choice not in ("1", "2"):
        raise ValueError("choose 1–4 or q")
    args = ["test" if choice == "1" else "bench"]
    args += [
        "--vm",
        *(input("VMs: current / all / cpython pypy graalpy [current]: ").split() or ["current"]),
    ]
    print("Solutions: base (standalone solutions), " + ", ".join(solution_catalog()))
    for name in input("Solutions (space-separated) [all]: ").split():
        args += ["--solution", name]
    if choice == "1" and input("Include stress tests? [y/N]: ").lower() == "y":
        args += ["--stress"]
    if choice == "2":
        default_metrics = " ".join(METRICS)
        default_sizes = " ".join(map(str, DEFAULT_SIZES))
        args += [
            "--metrics",
            *(
                input(f"Metrics: time / memory / time memory [{default_metrics}]: ").split()
                or list(METRICS)
            ),
        ]
        args += [
            "--sizes",
            *(input(f"Digit sizes [{default_sizes}]: ").split() or list(map(str, DEFAULT_SIZES))),
        ]
        if input("Quick smoke measurement? [Y/n]: ").lower() != "n":
            args += ["--quick"]
        if output := input(
            "Output directory (blank for automatic; existing run artifacts are replaced): "
        ).strip():
            args += ["--output", output]
        if input("Save comparison chart? [y/N]: ").lower() == "y":
            args += ["--plot"]
    return args


def targets(args: argparse.Namespace, base: Path) -> dict[str, Path]:
    if "all" in args.vm and args.vm != ["all"]:
        raise ValueError("use --vm all alone")
    names = VMS if args.vm == ["all"] else args.vm
    names = list(dict.fromkeys(sys.implementation.name if n == "current" else n for n in names))
    overrides = {}
    for mapping in args.python:
        vm, separator, path = mapping.partition("=")
        if not separator or vm not in names or not path or vm in overrides:
            raise ValueError("--python must be a unique selected VM=PATH")
        overrides[vm] = Path(path).expanduser().absolute()
    result = {}
    for vm in names:
        path = base / f".venv-{vm}" / "bin" / "python"
        if vm == sys.implementation.name and ("current" in args.vm or not path.is_file()):
            path = Path(sys.executable)
        result[vm] = overrides.get(vm, path)
    return result


def run(command: list[str], base: Path, env: dict[str, str], timeout: int) -> None:
    """Stream output; stop the job's workers as well on cancellation or timeout."""
    with subprocess.Popen(command, cwd=base, env=env, start_new_session=True) as process:
        try:
            code = process.wait(timeout=timeout)
        except (KeyboardInterrupt, subprocess.TimeoutExpired):
            if os.name == "posix":
                os.killpg(process.pid, signal.SIGKILL)
            else:
                process.kill()
            process.wait()
            raise
    if code:
        raise subprocess.CalledProcessError(code, command)


def execute(args: argparse.Namespace, extra: list[str]) -> int:
    if extra and args.command != "test":
        raise ValueError("arguments after -- are supported only for test (forwarded to pytest)")
    if args.command == "list":
        print("\n".join(solution_catalog()))
        print("base (all standalone solutions)")
        print("tuned.reverse (current VM's policy)")
        return 0
    base = checkout()
    if base is None:
        raise ValueError("tests, benchmarks, and reports require a project checkout")
    # Benchmark modules deliberately live beside tests, outside the installed library.
    if str(base) not in sys.path:
        sys.path.insert(0, str(base))
    if args.command == "report":
        reporting = import_module("benchmarks.report")
        reporting.report(reporting.result_paths(args.results), args.plot)
        return 0
    selected = targets(args, base)
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join(
        [str(base / "src"), str(base), *filter(None, [env.get("PYTHONPATH")])]
    )
    selection = []
    select_solutions(args.solution)
    for name in args.solution or []:
        selection += ["--solution", name]
    output = None
    if args.command == "bench":
        output = args.output or Path("benchmark-results") / (
            datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + uuid4().hex[:6]
        )
        output = output.absolute()
        output.mkdir(parents=True, exist_ok=True)
        print(f"Results: {output}", flush=True)
    with ExitStack() as stack:
        staging = (
            Path(stack.enter_context(TemporaryDirectory(prefix=".run-", dir=output)))
            if output is not None
            else Path()
        )
        outcomes, artifacts = {}, []
        for vm, python in selected.items():
            print(f"\n=== {vm}: {python} ===", flush=True)
            try:
                info = subprocess.run(
                    [
                        str(python),
                        "-c",
                        "import sys; print(sys.implementation.name, sys.version_info.major, "
                        "sys.version_info.minor, sys.version.split()[0])",
                    ],
                    cwd=base,
                    env=env,
                    capture_output=True,
                    text=True,
                    check=True,
                    timeout=PROBE_TIMEOUT,
                ).stdout.split()
                if len(info) != 4 or info[0] != vm or (int(info[1]), int(info[2])) < (3, 12):
                    raise ValueError(f"expected {vm} with Python >=3.12; got {' '.join(info)}")
                print(f"Python {info[3]}", flush=True)
                if args.command == "test":
                    run(
                        [
                            str(python),
                            "-m",
                            "pytest",
                            "-q",
                            *selection,
                            *(["--run-stress"] if args.stress else []),
                            *extra,
                        ],
                        base,
                        env,
                        args.timeout,
                    )
                else:
                    assert output is not None
                    measurement = []
                    for option in ("inputs", "seed", "pattern", "processes"):
                        if (value := getattr(args, option)) is not None:
                            measurement += [f"--{option}", str(value)]
                    for metric in dict.fromkeys(args.metrics):
                        path = staging / f"{vm}-{metric}.json"
                        module = "timing" if metric == "time" else "memory"
                        quick = (
                            ["--processes", "1", "--values", "2", "--warmups", "0", "--loops", "1"]
                            if metric == "time"
                            else ["--processes", "1"]
                        )
                        run(
                            [
                                str(python),
                                "-m",
                                f"benchmarks.{module}",
                                *selection,
                                "--sizes",
                                *map(str, args.sizes),
                                "-o",
                                str(path),
                                *measurement,
                                *(quick if args.quick else []),
                            ],
                            base,
                            env,
                            args.timeout,
                        )
                        artifacts.append(path)
                outcomes[vm] = "PASS"
            except (OSError, ValueError, subprocess.SubprocessError) as error:
                outcomes[vm] = f"FAIL ({error})"
                print(outcomes[vm], flush=True)
        print("\nSummary")
        for vm, outcome in outcomes.items():
            print(f"  {vm:8} {outcome}")
        success = all(value == "PASS" for value in outcomes.values())
        if artifacts:
            try:
                reporting = import_module("benchmarks.report")
                plot = staging / "comparison.png" if args.plot else None
                reporting.report(artifacts, plot)
                if plot is not None:
                    artifacts.append(plot)
            except Exception as error:
                success = False
                print(f"Report failed: {error}", file=sys.stderr)
        if success and artifacts and output is not None:
            names = ["sources.zip", "comparison.txt"]
            names += [f"comparison.{extension}" for extension in ("csv", "png", "svg")]
            names += [
                f"{vm}-{name}"
                for vm in VMS
                for name in (
                    "time.json",
                    "memory.json",
                    "time.log",
                    "memory.log",
                    "tests.log",
                    "stability.log",
                )
            ]
            for name in names:
                (output / name).unlink(missing_ok=True)
            for path in artifacts:
                path.replace(output / path.name)
        return 0 if success else 1


def main() -> None:
    cli = parser()
    interactive = len(sys.argv) == 1 and sys.stdin.isatty()
    try:
        while True:
            try:
                argv = menu() if interactive else sys.argv[1:]
                if argv is None:
                    return
                if not argv:
                    cli.print_help()
                    return
                split = argv.index("--") if "--" in argv else len(argv)
                args = cli.parse_args(argv[:split])
                code = execute(args, argv[split + 1 :])
                if not interactive:
                    raise SystemExit(code)
            except (OSError, ValueError, ImportError) as error:
                print(f"Error: {error}", file=sys.stderr)
                if not interactive:
                    raise SystemExit(2) from error
            except SystemExit as error:
                if not interactive:
                    raise
                if error.code:
                    print("Please check the selection and try again.")
    except EOFError:
        return
    except KeyboardInterrupt:
        print("\nCancelled.", file=sys.stderr)
        raise SystemExit(130) from None
