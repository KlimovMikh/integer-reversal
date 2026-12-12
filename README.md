# Integer reversal

Compare decimal digit reversal algorithms on CPython, PyPy and GraalPy:
`123 → 321`, `-120 → -21`, `0 → 0`.

## Overview

| Solution | Method |
| --- | --- |
| `arithmetic` | Extract one digit at a time with `divmod`. |
| `chunked` | Process nine-digit blocks. |
| `slicing` | Reverse decimal text, with fallbacks for large integers. |
| `gmp_slicing`, `gmp_bytes` | Use GMP conversion with different integer transport methods. |
| `tuned.reverse` | Select the current VM's hybrid policy on CPython, PyPy or GraalPy. |

The [technical report](final_report.pdf) in the project root examines each solution
theoretically and empirically, explains its design decisions, and describes the
study's methodology and findings.

All solutions follow the [Reversal protocol](src/reversal/contract.py): exact built-in
integers in and out, sign preserved, trailing input zeros discarded. Other types
raise `TypeError`. Public solution functions are discovered automatically by tests
and benchmarks.

Python 3.12+ is required. The library has no mandatory dependencies; optional
`gmpy2` enables GMP solutions on CPython/PyPy, but is excluded on GraalPy.
`tuned.cpython`, `tuned.pypy` and their `tuned.reverse` aliases require GMP to
support the full input domain: small inputs can work without it, but larger ones
raise `ImportError`. Install the `gmp` extra, or use `slicing` for a dependency-free
solution. The GraalPy policy does not require GMP.
The `bench` dependency group supplies pytest, Hypothesis and pyperf. The `dev` group
includes it plus Matplotlib, NumPy, Ruff and Pyrefly.

| Directory | Contents |
| --- | --- |
| `src/reversal/` | Solutions, tuned policies and protocol. |
| `src/reversal_tools/` | CLI, interactive menu and shared measurement utilities. |
| `tests/`, `benchmarks/` | Correctness tests; timing, memory and reporting. |
| `experiments/` | Standalone investigation scripts and usage instructions. |
| `benchmark-results/` | Generated benchmark outputs. |

## Start

Install [uv](https://docs.astral.sh/uv/getting-started/installation/). Then install 
interpreters (also called VMs below) with uv by running:

```sh
uv python install cpython@3.12 pypy@3.12 graalpy@3.13
```

Run these commands from the repository root on macOS or Linux:

```sh
export UV_PROJECT_ENVIRONMENT=.venv-cpython
uv sync --locked --python cpython@3.12 --extra gmp
uv run --no-sync reversal
```

uv downloads Python if needed and creates the environment. **Set the export in
each new terminal session** so subsequent `uv` commands use `.venv-cpython` instead
of creating `.venv`. No activation is needed.

### VM environments

For cross-VM runs, prepare the other two environments from the same lockfile:

```sh
UV_PROJECT_ENVIRONMENT=.venv-pypy uv sync --locked --python pypy@3.12 --no-dev --group bench --extra gmp
UV_PROJECT_ENVIRONMENT=.venv-graalpy uv sync --locked --python graalpy@3.13 --no-dev --group bench
```

These overrides apply only to their individual commands. The CLI uses the three
`.venv-<vm>` environments; only CPython needs plotting and development tools. Run
the tui, testing, benching commands, etc. from cpython venv.
Use a recent uv with support for all three runtimes.

The menu offers tests, benchmarks, reports and solution listing. Use it for
interactive runs, or use direct commands to specify the report's workload settings.
The examples below show basic usage

`--quick` does not reproduce report measurements and is present for a smoke check of 
benchmarks working as intended.

```sh
uv run --no-sync reversal list
uv run --no-sync reversal test --vm all --stress
uv run --no-sync reversal bench --vm all --solution slicing --sizes 10 100 1000 --quick \
  --output benchmark-results/smoke --plot
uv run --no-sync reversal report benchmark-results/smoke --plot benchmark-results/smoke/comparison.png
```

Omit `--vm` for the current VM or `--solution` for all available solutions. Repeat
`--solution` to select several, or use `--solution base` for standalone solutions.
After setup, `--no-sync` reuses the installed environment without resolving or
removing extras. Rerun `uv sync --locked --extra gmp` explicitly when dependencies
change. `--no-sync` does not install missing dependencies.
Use `uv run --no-sync reversal <command> --help` for remaining options.

Benchmarks save JSON under `benchmark-results/`; `--output DIR` chooses the location.
A successful rerun replaces the directory's generated run artifacts, including
results for VMs or metrics omitted from that rerun; it does not append to a sweep.
Notes and subdirectories are preserved. Measurement or report-generation failures
preserve previous results; unpublished measurements from failed runs are discarded.

Reports print numerical medians and optionally plot time and whole-process peak
memory. Memory includes the runtime and libraries, not just algorithm allocations.
JSON retains samples and metadata. Benchmark reports do not export CSV; redirect
terminal output to save the printed report.

## Repeating tech report results

Below are commands with which you can reproduce benchmarking results stated in tech report.

For base solutions:

```sh
# first test all just in case
uv run --no-sync reversal test --vm all --stress --timeout 3600

uv run --no-sync reversal bench \
  --vm all --solution base --metrics time \
  --sizes 10 100 1000 5000 \
  --inputs 4 --pattern random --seed 1729 --processes 3 \
  --timeout 3600 --output benchmark-results/report/base-time

uv run --no-sync reversal bench \
  --vm all --solution base --metrics memory \
  --sizes 10 1000 20000 \
  --inputs 4 --pattern random --seed 1729 --processes 3 \
  --timeout 3600 --output benchmark-results/report/base-memory

for vm in cpython pypy graalpy; do
  uv run --no-sync reversal report \
    "benchmark-results/report/base-time/${vm}-time.json" \
    --plot "benchmark-results/report/base-time-${vm}.png"

  uv run --no-sync reversal report \
    "benchmark-results/report/base-memory/${vm}-memory.json" \
    --plot "benchmark-results/report/base-memory-${vm}.png"
done
```

For tuned hybrid solutions:

```sh
# first test all just in case
uv run --no-sync reversal test --vm all --stress --timeout 3600

uv run --no-sync reversal bench \
  --vm cpython pypy --solution tuned.reverse --metrics time \
  --sizes 10 100 1000 5000 20000 100000 1000000 \
  --inputs 4 --pattern random --seed 1729 --processes 3 \
  --timeout 3600 --output benchmark-results/report/tuned-time-cpython-pypy

uv run --no-sync reversal bench \
  --vm graalpy --solution tuned.reverse --metrics time \
  --sizes 10 100 1000 5000 20000 100000 \
  --inputs 4 --pattern random --seed 1729 --processes 3 \
  --timeout 3600 --output benchmark-results/report/tuned-time-graalpy

uv run --no-sync reversal bench \
  --vm cpython pypy --solution tuned.reverse --metrics memory \
  --sizes 10 1000 20000 100000 1000000 \
  --inputs 4 --pattern random --seed 1729 --processes 3 \
  --timeout 3600 --output benchmark-results/report/tuned-memory-cpython-pypy

uv run --no-sync reversal bench \
  --vm graalpy --solution tuned.reverse --metrics memory \
  --sizes 10 1000 20000 100000 \
  --inputs 4 --pattern random --seed 1729 --processes 3 \
  --timeout 3600 --output benchmark-results/report/tuned-memory-graalpy

uv run --no-sync reversal report \
  benchmark-results/report/tuned-time-cpython-pypy \
  benchmark-results/report/tuned-time-graalpy \
  --plot benchmark-results/report/tuned-time.png

uv run --no-sync reversal report \
  benchmark-results/report/tuned-memory-cpython-pypy \
  benchmark-results/report/tuned-memory-graalpy \
  --plot benchmark-results/report/tuned-memory.png
```

## Experiments

Each investigation is one file, with artifacts in its matching subdirectory by default:

```sh
uv run --no-sync experiments/divmod.py
uv run --no-sync experiments/constants.py --vm all --output benchmark-results/constants
```

The constants experiment requires a new or empty output directory for each measurement run.
See [experiments/README.md](experiments/README.md) for commands and methodology.
Experiments are separate from the TUI.

## Development

```sh
uv run --no-sync ruff check src tests benchmarks experiments
uv run --no-sync ruff format --check src tests benchmarks experiments
uv run --no-sync pyrefly check
uv run --no-sync reversal test --vm all --stress
```

Add public solution functions to `src/reversal/solutions.py` if you wish to; prefix helpers with
`_`. Shared tests and ordinary benchmarks pick up new solutions automatically.

Build and install the library into a separate environment:

```sh
uv build
uv venv .venv-package --python cpython@3.12
uv pip install --python .venv-package/bin/python dist/reversal_exercise-0.1.0-py3-none-any.whl
.venv-package/bin/python -c 'from reversal.solutions import slicing; print(slicing(-120))'
```

For GMP support, replace the wheel-install command above with:

```sh
uv pip install --python .venv-package/bin/python './dist/reversal_exercise-0.1.0-py3-none-any.whl[gmp]'
```

The wheel provides the typed `reversal` library and the `reversal` entry point.
The library works independently; the TUI requires a checkout with tests, benchmarks
and their dependencies. Build outputs live in `dist/`; the example prints `-21`.
