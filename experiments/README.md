# Small experiments

One experiment, one Python file. Run from the repository root after the README's VM setup;
no TUI, launcher, or configuration file is required. Settings are constants near
the top of each script. Generated artifacts are local and are not included here.
`uv sync --extra gmp` installs the native backend used by the CPython/PyPy hybrid.
The commands use `--no-sync` to preserve that setup; they do not install dependencies.
Cross-VM runs require the prepared environments described in [VM setup](../README.md#vm-environments).

Run timing experiments sequentially and inspect pyperf warnings before drawing
conclusions. Runtime versions, hardware, warmup and input selection affect timings.

## Cost-model constants — `constants.py`

```sh
uv run --no-sync experiments/constants.py
```

Runs all three VMs sequentially (96 fresh processes). Use `--vm cpython` for one VM.
Each run writes raw JSON, `fits.json`, `coefficients.csv`, `fits.png` and `errors.png` under a fresh
`experiments/constants/run-*` directory. To reanalyze: `uv run --no-sync experiments/constants.py --analyze-only --output DIR` (add `--vm` for a single-VM run).
NumPy and Matplotlib are needed only in the controller; CPython/PyPy workers need GMP.

Eight fitting seeds and eight separate validation seeds each use two fresh processes.
Each process times four signed random inputs per size, with seven calibrated timing
batches after warmup. VM jobs and case order are randomized. Arithmetic/chunked use
`T_ns = A*d² + B*d + 1000*C`; conversion methods use the local model
`T_us = K*(d/1000)^p`. Slicing is restricted to its native conversion range.

The 95% percentile bootstrap intervals use 5,000 resamples of whole seeds and
processes, preserving dependence across sizes; batches are not treated as independent
replications. Validation uses **both unseen seeds and unseen sizes**. Reports include
mean absolute percentage error with its own interval, empirical tail errors,
size-range sensitivity, and warmup/session drift. Intervals describe fitted constants
under this protocol, not future-call ranges, universal constants or guarantees of
95% coverage. This follows the hierarchical repetition principle described by
[Kalibera and Jones](https://kar.kent.ac.uk/33611/). Raw samples are never silently trimmed;
incompatible provenance or incomplete grids are rejected.

Measured on macOS ARM64 with CPython 3.12.16, PyPy 8.0.1/Python 3.12.15 and
GraalPy/Python 3.13.14 (Java 25.0.5.1). `A` is in ns/digit²; brackets are 95% CIs:

| VM | Arithmetic A | Chunked A | Held-out mean error, arithmetic / chunked |
| --- | --- | --- | --- |
| CPython | 0.35641 [0.35282, 0.36132] | 0.04011 [0.03981, 0.04048] | 1.30% / 1.36% |
| PyPy | 0.34829 [0.34382, 0.35462] | 0.03930 [0.03862, 0.04032] | 1.21% / 1.52% |
| GraalPy | 0.39678 [0.39119, 0.40376] | 0.04390 [0.04257, 0.04536] | 4.11% / 4.88% |

**Interpretation:** the leading arithmetic/chunked ratio is roughly nine. Conversion
power laws have 2.9–7.9% held-out mean error despite narrow coefficient intervals;
GMP scale estimates shift 6–10% when the lower fit cutoff changes. GraalPy arithmetic
and chunked show >10% early/late timing changes in 13% and 21% of cases, respectively

## `divmod` versus separate operations — `divmod.py`

```sh
uv run --no-sync experiments/divmod.py
```

Compares `solutions.arithmetic` with a local implementation using separate `//`
and `%` operations. Both candidates receive the same mixed-pattern inputs with
alternating signs, plus zero. Sizes are 10, 20, 100 and 1,000 digits. Correctness
is checked before timing and measured outputs are checked afterward. Timing
includes iteration and storing outputs. The alternative implementation is
intentionally excluded from the main solution catalog.

The generated plot shows separate-operation time divided by `divmod` time:
above 1 favors `divmod`; below 1 favors separate operations.

To measure another VM while plotting in the controller environment:

```sh
uv run --no-sync experiments/divmod.py --python .venv-cpython/bin/python
uv run --no-sync experiments/divmod.py --python .venv-pypy/bin/python --warmups 12
uv run --no-sync experiments/divmod.py --python .venv-graalpy/bin/python --warmups 40
```

Use `-o PATH` to choose a JSON output path; the plot uses the same stem.

## Conversion costs — `conversions.py`

```sh
uv run --no-sync experiments/conversions.py
```

Measures integer/decimal conversion, text reversal, binary transport and available
GMP conversion stages for a 5,000-digit input. It first checks native conversion
under the current digit limit, then disables that limit in its own processes for
the stage measurements. Isolated stage timings need not sum to full-call timing.

## Switching thresholds — `thresholds.py`

```sh
uv run --no-sync experiments/thresholds.py
```

Compares candidate algorithms and the tuned policy near the current VM's switching
boundaries using two input seeds. It selects a VM-specific size grid and does not
automatically retune the policy. Treat any crossover as specific to the measured
environment and workload.

The report's additional GraalPy run compares slicing and balanced splitting at
896, 960, 1,000 and 1,250 digits, using both seeds, three processes, five values,
60 warmups and a 0.03-second minimum sample duration:

```sh
mkdir -p experiments/thresholds
.venv-graalpy/bin/python experiments/thresholds.py --extended-graal -o experiments/thresholds/graalpy-extended.json
```

The normal grid keeps its original settings. Extra pyperf flags can override sampling
settings, but are unnecessary for reproducing the report's extended run.

## Input order — `mixed.py`

```sh
uv run --no-sync experiments/mixed.py
```

Compares grouped and shuffled input order for the current VM's tuned policy.
Each size—10, 100, 1,000 and 5,000 digits—contributes eight random signed inputs.
Defaults match the report: five processes, eight measured values per process,
a 0.03-second minimum sample duration, and 3/12/40 warmups on CPython/PyPy/GraalPy.
Run the same file with `.venv-pypy/bin/python` or `.venv-graalpy/bin/python`
to measure those VMs.
The repeated finite batch tests ordering effects for that workload; it cannot
establish that input order is irrelevant in general.

## JIT warmup — `jit.py`

```sh
.venv-pypy/bin/python experiments/jit.py
```

Measures successive batches of 18-digit arithmetic with compilation enabled and
disabled on PyPy or GraalPy: each mode runs in three fresh processes, with 20 batches
of 10,000 calls per process. Each repetition also has a separate traced process;
trace timings are excluded from the on/off comparison. CPython runs three baseline
processes. Use `.venv-graalpy/bin/python experiments/jit.py` for GraalPy.

Batch logs are saved as `<vm>-<mode>-<repeat>.txt`, with separate
`<vm>-trace-<repeat>.log` files under `experiments/jit/`. Use `--output DIR`
to choose another directory. Re-running replaces these files.

Timings include the loop and correctness checks, which also benefit from JIT;
the comparison does not isolate algorithm speedup. Trace timings include logging
overhead.

## Memory retention — `memory.py`

```sh
uv run --no-sync experiments/memory.py
```

Compares cold/discarded, warmed/discarded and warmed/retained output handling for
20,000-digit inputs. Each mode runs in a separate process and records peak RSS
across five rounds, followed by output release and garbage collection.

Peak RSS is a high-water mark, so it cannot show memory falling after release or
establish whether there is a leak. It includes the whole process, including imports
and runtime memory, rather than only algorithm allocations. Linux reads `VmHWM`
from `/proc/self/status` to avoid pre-exec memory contamination; macOS keeps
`ru_maxrss`. These are OS-reported peaks
