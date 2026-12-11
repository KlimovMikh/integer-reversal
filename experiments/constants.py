import argparse
import csv
import hashlib
import json
import os
import platform
import random
import statistics
import subprocess
import sys
import time
from datetime import UTC, datetime
from importlib import import_module
from pathlib import Path
from typing import Any
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from reversal import solutions
from reversal_tools.workloads import cases

VMS = ("cpython", "pypy", "graalpy")
TRAIN_SEEDS = (1729, 92734, 48317, 61843, 32059, 74101, 85009, 20947)
TEST_SEEDS = (10211, 23497, 36901, 45763, 58013, 69371, 78607, 91801)
REPEATS, INPUTS, SAMPLES = 2, 4, 7
TRAIN_SIZES = (512, 1024, 2048, 4096, 8192, 16384)
TEST_SIZES = (768, 1536, 3072, 6144, 12288)
MIN_SECONDS = 0.008
WARMUP = {"cpython": 0.04, "pypy": 0.12, "graalpy": 0.25}
INITIAL_WARMUP = {"cpython": 0.05, "pypy": 0.5, "graalpy": 1.5}
BOOTSTRAPS, RANDOM_SEED, TIMEOUT = 5000, 20261212, 300
PROTOCOL = "seed-process-block-bootstrap-v1"


def candidates(vm):
    return ["arithmetic", "chunked", "slicing"] + (
        [] if vm == "graalpy" else ["gmp_slicing", "gmp_bytes"]
    )


def sizes(name, phase):
    grid = TRAIN_SIZES if phase == "train" else TEST_SIZES
    return tuple(d for d in grid if name != "slicing" or d <= 4096)


def batch(fn, inputs, outputs, loops):
    started = time.perf_counter()
    for _ in range(loops):
        for index, value in enumerate(inputs):
            outputs[index] = fn(value)
    return time.perf_counter() - started


def measure(phase, seed, repeat, destination):
    started = time.time()
    vm = sys.implementation.name
    sys.set_int_max_str_digits(4300)
    names = candidates(vm)
    backend = solutions._gmp() if vm != "graalpy" else None
    plan = [(name, d) for name in names for d in sizes(name, phase)]
    random.Random(seed + repeat * RANDOM_SEED).shuffle(plan)
    warmed = set()
    rows = []
    for name, digits in plan:
        fn = getattr(solutions, name)
        workload = cases(digits, INPUTS, seed, "random")
        inputs, expected = map(list, zip(*workload, strict=True))
        outputs = [0] * INPUTS
        for value, wanted in workload:
            actual = fn(value)
            if type(actual) is not int or actual != wanted:
                raise ValueError(f"incorrect result: {name}/{digits}")
        until = time.perf_counter() + (WARMUP[vm] if name in warmed else INITIAL_WARMUP[vm])
        while time.perf_counter() < until:
            batch(fn, inputs, outputs, 1)
        warmed.add(name)
        loops = 1
        while batch(fn, inputs, outputs, loops) < MIN_SECONDS:
            loops *= 2
        values = []
        for _ in range(SAMPLES):
            elapsed = batch(fn, inputs, outputs, loops)
            if outputs != expected or any(type(v) is not int for v in outputs):
                raise ValueError(f"incorrect timed output: {name}/{digits}")
            values.append(elapsed / (loops * INPUTS))
        rows.append(dict(solution=name, digits=digits, loops=loops, seconds=values))
    metadata = dict(
        protocol=PROTOCOL,
        vm=vm,
        version=sys.version,
        platform=platform.platform(),
        machine=platform.machine(),
        processor=platform.processor(),
        gmpy2=backend.version() if backend else None,
        gmp=backend.mp_version() if backend else None,
        inputs=INPUTS,
        samples=SAMPLES,
        limit=sys.get_int_max_str_digits(),
        pattern="random",
        min_seconds=MIN_SECONDS,
        warmup=WARMUP[vm],
        initial_warmup=INITIAL_WARMUP[vm],
        clock=time.get_clock_info("perf_counter").resolution,
        hashes={
            name: hashlib.sha256(path.read_bytes()).hexdigest()
            for name, path in {
                "solutions": Path(solutions.__file__),
                "workloads": Path(cases.__code__.co_filename),
                "experiment": Path(__file__),
            }.items()
        },
    )
    destination.write_text(
        json.dumps(
            dict(
                metadata=metadata,
                phase=phase,
                seed=seed,
                repeat=repeat,
                rows=rows,
                finished=datetime.now(UTC).isoformat(),
                started=started,
                duration_seconds=time.time() - started,
                pid=os.getpid(),
            ),
            indent=2,
        )
    )


def load_runs(output, vm):
    groups = {}
    reference = None
    for phase, seeds in (("train", TRAIN_SEEDS), ("test", TEST_SEEDS)):
        items = []
        expected = {(name, d) for name in candidates(vm) for d in sizes(name, phase)}
        for seed in seeds:
            for repeat in range(REPEATS):
                path = output / f"{vm}-{phase}-{seed}-{repeat}.json"
                item = json.loads(path.read_text())
                if (item["phase"], item["seed"], item["repeat"]) != (phase, seed, repeat):
                    raise ValueError(f"incorrect run identity: {path}")
                meta = item["metadata"]
                if meta["vm"] != vm or meta["protocol"] != PROTOCOL:
                    raise ValueError(f"incorrect VM/protocol: {path}")
                if reference is None:
                    reference = meta
                if meta != reference:
                    raise ValueError(f"incompatible provenance/settings: {path}")
                rows = item["rows"]
                if (
                    len(rows) != len(expected)
                    or {(r["solution"], r["digits"]) for r in rows} != expected
                ):
                    raise ValueError(f"incorrect measurement grid: {path}")
                if any(
                    len(r["seconds"]) != SAMPLES
                    or any(not 0 < v < float("inf") for v in r["seconds"])
                    for r in rows
                ):
                    raise ValueError(f"invalid timing samples: {path}")
                items.append(item)
        groups[phase] = items
    return groups, reference


def analyze(output, vms):
    np = import_module("numpy")
    Figure = import_module("matplotlib.figure").Figure
    FigureCanvasAgg = import_module("matplotlib.backends.backend_agg").FigureCanvasAgg
    figure = Figure(figsize=(12, 4 * len(vms)))
    FigureCanvasAgg(figure)
    axes = figure.subplots(len(vms), 2, squeeze=False)
    errors = Figure(figsize=(6 * len(vms), 4))
    FigureCanvasAgg(errors)
    error_axes = errors.subplots(1, len(vms), squeeze=False)[0]
    results = {}
    for vm_index, vm in enumerate(vms):
        groups, metadata = load_runs(output, vm)
        result: dict[str, Any] = {
            "metadata": metadata,
            "analysis": {
                "bootstrap_replicates": BOOTSTRAPS,
                "bootstrap_seed": RANDOM_SEED,
                "numpy_version": np.__version__,
                "python_version": sys.version,
                "source_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            },
            "solutions": {},
        }
        leading_draws = {}
        for color_index, name in enumerate(candidates(vm)):
            arrays = {}
            for phase, seeds in (("train", TRAIN_SEEDS), ("test", TEST_SEEDS)):
                arrays[phase] = np.array(
                    [
                        [
                            statistics.median(
                                next(
                                    r["seconds"]
                                    for r in item["rows"]
                                    if (r["solution"], r["digits"]) == (name, d)
                                )
                            )
                            * 1e6
                            for d in sizes(name, phase)
                        ]
                        for item in groups[phase]
                    ]
                ).reshape(len(seeds), REPEATS, -1)
            train, test = arrays["train"], arrays["test"]
            d = np.array(sizes(name, "train"), dtype=float)
            test_d = np.array(sizes(name, "test"), dtype=float)
            quadratic = name in ("arithmetic", "chunked")

            def design(digits, quadratic=quadratic):
                x = digits / 1000
                return (
                    np.column_stack((x * x, x, np.ones(len(x))))
                    if quadratic
                    else np.column_stack((np.ones(len(x)), np.log(x)))
                )

            def fit(y, mask=None, d=d, quadratic=quadratic):
                mask = np.ones(len(d), dtype=bool) if mask is None else mask
                weights = (1000 / d[mask]) ** 2 if quadratic else np.ones(sum(mask))
                target = y[..., mask] if quadratic else np.log(y[..., mask])
                return (target * weights) @ np.linalg.pinv(design(d[mask]) * weights[:, None]).T

            def predict(beta, digits, quadratic=quadratic):
                y = beta @ design(digits).T
                return y if quadratic else np.exp(y)

            def resample(data, offset):
                rng = np.random.default_rng(RANDOM_SEED + offset)
                seed_idx = rng.integers(len(data), size=(BOOTSTRAPS, len(data)))
                process_idx = rng.integers(REPEATS, size=(BOOTSTRAPS, len(data), REPEATS))
                return data[seed_idx[:, :, None], process_idx]

            y = train.mean(axis=(0, 1))
            beta = fit(y)
            draws = fit(resample(train, 0).mean(axis=(1, 2)))
            predicted = predict(beta, test_d)
            predicted_draws = predict(draws, test_d)
            error = abs(predicted / test - 1) * 100
            test_draws = resample(test, 1)
            error_draws = abs(predicted_draws[:, None, None, :] / test_draws - 1) * 100
            mape_draws = error_draws.mean(axis=(1, 2, 3))
            signed_error = (predicted / test.mean(axis=(0, 1)) - 1) * 100
            signed_ci = np.quantile(
                (predicted_draws / test_draws.mean(axis=(1, 2)) - 1) * 100,
                [0.025, 0.975],
                axis=0,
            )
            coefficients = beta.copy()
            coefficient_draws = draws.copy()
            if quadratic:
                coefficients[0] /= 1000
                coefficient_draws[:, 0] /= 1000
            else:
                coefficients[0] = np.exp(beta[0])
                coefficient_draws[:, 0] = np.exp(draws[:, 0])
            high_beta = fit(y, d >= (2048 if quadratic else 1024))
            high_leading = high_beta[0] / 1000 if quadratic else np.exp(high_beta[0])
            per_repeat = [fit(train[:, repeat].mean(axis=0)) for repeat in range(REPEATS)]
            repeat_leading = [b[0] / 1000 if quadratic else np.exp(b[0]) for b in per_repeat]
            drifts = [
                statistics.median(r["seconds"][-3:]) / statistics.median(r["seconds"][:3])
                for item in groups["train"] + groups["test"]
                for r in item["rows"]
                if r["solution"] == name
            ]
            ci = np.quantile(coefficient_draws, [0.025, 0.975], axis=0).T.tolist()
            leading_draws[name] = coefficient_draws[:, 0]
            row: dict[str, Any] = dict(
                model="T_us = A*d^2/1000 + B*d/1000 + C" if quadratic else "T_us = K*(d/1000)^p",
                parameters=["A_ns_per_digit2", "B_ns_per_digit", "C_us"]
                if quadratic
                else ["K_us", "p"],
                coefficients=coefficients.tolist(),
                ci95=ci,
                heldout_mape=float(error.mean()),
                heldout_mape_ci95=np.quantile(mape_draws, [0.025, 0.975]).tolist(),
                heldout_p95_error=float(np.quantile(error, 0.95)),
                heldout_max_error=float(error.max()),
                range_sensitivity_percent=float((high_leading / coefficients[0] - 1) * 100),
                repeat_leading=repeat_leading,
                within_process_drift_p10_p50_p90=np.quantile(drifts, [0.1, 0.5, 0.9]).tolist(),
                within_process_drift_over_10pct=float(np.mean(abs(np.array(drifts) - 1) > 0.1)),
                train_digits=d.tolist(),
                test_digits=test_d.tolist(),
                train_mean_us=y.tolist(),
                test_mean_us=test.mean(axis=(0, 1)).tolist(),
                prediction_us=predicted.tolist(),
                mean_prediction_ci95_us=np.quantile(
                    predicted_draws, [0.025, 0.975], axis=0
                ).T.tolist(),
                nonpositive_prediction_fraction=float(np.mean(predicted_draws <= 0)),
                signed_mean_error_percent=signed_error.tolist(),
                signed_mean_error_ci95=signed_ci.T.tolist(),
            )
            result["solutions"][name] = row
            axis = axes[vm_index, 0 if quadratic else 1]
            color = f"C{color_index}"
            axis.plot(d, y, "o", color=color, fillstyle="none")
            axis.plot(test_d, predicted, label=name, color=color)
            axis.plot(test_d, test.mean(axis=(0, 1)), "x", color=color)
            interval = np.quantile(predicted_draws, [0.025, 0.975], axis=0)
            axis.fill_between(test_d, interval[0], interval[1], alpha=0.15, color=color)
            error_axes[vm_index].plot(test_d, signed_error, "o-", label=name, color=color)
            error_axes[vm_index].fill_between(
                test_d, signed_ci[0], signed_ci[1], alpha=0.15, color=color
            )
            print(
                f"{vm:8} {name:12} {coefficients[0]:.6g} [{ci[0][0]:.6g}, {ci[0][1]:.6g}] "
                f"held-out MAPE {row['heldout_mape']:.2f}% {row['heldout_mape_ci95']}"
            )
            if row["within_process_drift_over_10pct"] > 0.1:
                print(
                    f"  Instability: {row['within_process_drift_over_10pct']:.1%} of cases "
                    "changed >10% between early/late batches; steady state is not established."
                )
        result["arithmetic_chunked_A_ratio"] = {
            "estimate": result["solutions"]["arithmetic"]["coefficients"][0]
            / result["solutions"]["chunked"]["coefficients"][0],
            "ci95": np.quantile(
                leading_draws["arithmetic"] / leading_draws["chunked"], [0.025, 0.975]
            ).tolist(),
        }
        results[vm] = result
        for axis in axes[vm_index]:
            axis.set(
                xscale="log", yscale="log", xlabel="Decimal digits", ylabel="µs/call", title=vm
            )
            axis.grid(alpha=0.2)
            axis.legend(fontsize=7)
        error_axis = error_axes[vm_index]
        error_axis.axhline(0, color="gray", linestyle="--")
        error_axis.set(
            xscale="log",
            xlabel="Decimal digits",
            title=vm,
            ylabel="Prediction / held-out mean − 1 (%)",
        )
        error_axis.grid(alpha=0.2)
        error_axis.legend(fontsize=7)
    figure.suptitle("Held-out sizes and seeds: crosses = measured; bands = pointwise mean-model CI")
    figure.tight_layout(rect=(0, 0, 1, 0.97))
    figure.savefig(output / "fits.png", dpi=160)
    errors.suptitle("Held-out bias with pointwise 95% seed/process bootstrap intervals")
    errors.tight_layout(rect=(0, 0, 1, 0.93))
    errors.savefig(output / "errors.png", dpi=160)
    (output / "fits.json").write_text(json.dumps(results, indent=2))
    with (output / "coefficients.csv").open("w", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["vm", "solution", "parameter", "estimate", "ci95_low", "ci95_high"])
        for vm, result in results.items():
            for name, row in result["solutions"].items():
                for parameter, coefficient, interval in zip(
                    row["parameters"], row["coefficients"], row["ci95"], strict=True
                ):
                    writer.writerow([vm, name, parameter, coefficient, *interval])


def main():
    parser = argparse.ArgumentParser(
        description="Constants with process/seed uncertainty and held-out error."
    )
    parser.add_argument("--vm", choices=("all", *VMS), default="all")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--analyze-only", action="store_true")
    parser.add_argument(
        "--worker", nargs=3, metavar=("PHASE", "SEED", "REPEAT"), help=argparse.SUPPRESS
    )
    args = parser.parse_args()
    if args.worker:
        measure(args.worker[0], int(args.worker[1]), int(args.worker[2]), args.output)
        return
    if args.analyze_only and args.output is None:
        parser.error("--analyze-only requires --output")
    output = args.output or Path(__file__).with_suffix("") / (
        datetime.now(UTC).strftime("run-%Y%m%d-%H%M%S-") + uuid4().hex[:6]
    )
    vms = VMS if args.vm == "all" else (args.vm,)
    if not args.analyze_only:
        output.mkdir(parents=True, exist_ok=True)
        if any(output.iterdir()):
            parser.error("choose a new or empty output directory")
        (output / "measurement-source.py").write_bytes(Path(__file__).read_bytes())
        root = Path(__file__).resolve().parents[1]
        jobs = []
        for repeat in range(REPEATS):
            round_jobs = [
                (vm, phase, seed, repeat)
                for vm in vms
                for phase, seeds in (("train", TRAIN_SEEDS), ("test", TEST_SEEDS))
                for seed in seeds
            ]
            random.Random(RANDOM_SEED + repeat).shuffle(round_jobs)
            jobs.extend(round_jobs)
        (output / "schedule.json").write_text(json.dumps(jobs, indent=2))
        for index, (vm, phase, seed, repeat) in enumerate(jobs, 1):
            print(f"[{index}/{len(jobs)}] {vm} {phase} seed={seed} repeat={repeat}", flush=True)
            python = root / f".venv-{vm}/bin/python"
            path = output / f"{vm}-{phase}-{seed}-{repeat}.json"
            subprocess.run(
                [
                    str(python),
                    str(Path(__file__).resolve()),
                    "--worker",
                    phase,
                    str(seed),
                    str(repeat),
                    "--output",
                    str(path.resolve()),
                ],
                check=True,
                timeout=TIMEOUT,
            )
    analyze(output, vms)
    print(f"Results: {output.resolve()}")


if __name__ == "__main__":
    main()
