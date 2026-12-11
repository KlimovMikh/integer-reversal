import warnings
from importlib import import_module
from pathlib import Path

import pyperf


def result_paths(paths: list[Path]) -> list[Path]:
    """Select measurement files only; other JSON files are not run results."""
    results = []
    for path in paths:
        if path.is_dir():
            results.extend(sorted(path.glob("*-time.json")))
            results.extend(sorted(path.glob("*-memory.json")))
        else:
            results.append(path)
    results = list(dict.fromkeys(path.resolve() for path in results))
    if not results:
        raise ValueError("no completed measurement files found")
    return results


def read_results(path: Path) -> list[dict]:
    rows = []
    for bench in pyperf.BenchmarkSuite.load(str(path)):
        meta = bench.get_metadata()
        unit = bench.get_unit()
        if unit not in ("second", "byte") or not {"solution", "digits"} <= meta.keys():
            raise ValueError(f"{path}: expected reversal timing or memory results")
        rows.append(
            dict(
                meta,
                unit=unit,
                median=bench.median(),
            )
        )
    return sorted(rows, key=lambda row: (row["digits"], row["solution"]))


def label(spec: str) -> str:
    return spec.removeprefix("reversal.").replace("solutions:", "").replace(":", ".")


def report(paths: list[Path], plot: Path | None = None) -> None:
    results = [(path, read_results(path)) for path in paths]
    configs = {}
    sources = {}
    for path, rows in results:
        print(f"\n{path}")
        print(f"{'Solution':24} {'Digits':>8} {'Median':>14}")
        for row in rows:
            timed = row["unit"] == "second"
            value = row["median"] * (1e6 if timed else 1 / 2**20)
            unit = "µs" if timed else "MiB"
            print(f"{label(row['solution']):24} {row['digits']:8} {value:10.4g} {unit}")
            config = tuple(
                row.get(key)
                for key in (
                    "inputs",
                    "seed",
                    "pattern",
                    "int_max_str_digits",
                    "workload_sha256",
                    "protocol",
                )
            )
            configs.setdefault(row["unit"], set()).add(config)
            keys = ["solutions_sha256", "measurement_sha256", "runner_sha256"]
            if row["solution"].startswith("reversal.tuned:"):
                keys.append("tuned_sha256")
            for key in keys:
                sources.setdefault((row["unit"], key), set()).add(row.get(key))
    if any(len(values) > 1 for values in configs.values()):
        warnings.warn(
            "Workload/protocol settings differ; these runs are not directly comparable.",
            stacklevel=2,
        )
    if any(len(values) > 1 for values in sources.values()):
        warnings.warn(
            "Source hashes differ; algorithm or measurement code changed between runs.",
            stacklevel=2,
        )
    if any(None in values for values in sources.values()):
        warnings.warn("Missing source hashes; code provenance cannot be verified.", stacklevel=2)
    print("\nMedians; raw samples and metadata remain in JSON. RSS is whole-process peak memory.")
    if plot:
        render(results, plot)


def render(results: list[tuple[Path, list[dict]]], output: Path) -> None:
    Figure = import_module("matplotlib.figure").Figure
    FigureCanvasAgg = import_module("matplotlib.backends.backend_agg").FigureCanvasAgg

    groups = {}
    for path, rows in results:
        for row in rows:
            vm = row.get("vm", row.get("python_implementation", "unknown"))
            key = (row["unit"], path, vm, row["solution"])
            groups.setdefault(key, []).append(row)
    units = [unit for unit in ("second", "byte") if any(key[0] == unit for key in groups)]
    series = sorted({(vm, spec) for _, _, vm, spec in groups})
    figure = Figure(figsize=(7 * len(units), 5))
    FigureCanvasAgg(figure)
    axes = figure.subplots(1, len(units), squeeze=False)
    for axis, unit in zip(axes[0], units, strict=True):
        scale = 1e6 if unit == "second" else 1 / 2**20
        for (group_unit, path, vm, spec), rows in groups.items():
            if group_unit != unit:
                continue
            rows = sorted(rows, key=lambda row: row["digits"])
            peers = [p for u, p, v, s in groups if (u, v, s) == (unit, vm, spec)]
            suffix = f" [{peers.index(path) + 1}]" if len(peers) > 1 else ""
            if suffix:
                print(f"Plot {vm} / {label(spec)}{suffix}: {path}")
            axis.plot(
                [r["digits"] for r in rows],
                [r["median"] * scale for r in rows],
                label=f"{vm} · {label(spec)}{suffix}",
                color=f"C{series.index((vm, spec)) % 10}",
                linestyle=("-", "--", ":", "-.")[peers.index(path) % 4],
                marker="o",
            )
        axis.set(
            xscale="log",
            xlabel="Decimal digits",
            title="Time" if unit == "second" else "Memory",
            ylabel="Time per call (µs)" if unit == "second" else "Peak RSS (MiB)",
        )
        if unit == "second":
            axis.set_yscale("log")
        else:
            axis.set_ylim(bottom=0)
        axis.grid(alpha=0.2)
        axis.legend(fontsize="small")
    figure.text(
        0.5,
        0.015,
        "Medians. RSS includes the runtime.",
        ha="center",
        fontsize=8,
        color="0.4",
    )
    figure.tight_layout(rect=(0, 0.05, 1, 1))
    output.parent.mkdir(parents=True, exist_ok=True)
    figure.savefig(output, dpi=160)
