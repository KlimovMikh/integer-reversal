import sys
from importlib import import_module
from importlib.util import find_spec
from inspect import getmembers, isfunction
from typing import cast

from reversal import Reversal, solutions
from reversal.solutions import GMP_SUPPORTED


def solution_catalog() -> dict[str, str]:
    """Public functions defined in solutions.py, plus the three tuned policies."""
    catalog = {
        name: f"reversal.solutions:{name}"
        for name, function in getmembers(solutions, isfunction)
        if not name.startswith("_") and function.__module__ == solutions.__name__
    }
    catalog.update({f"tuned.{vm}": f"reversal.tuned:{vm}" for vm in ("cpython", "pypy", "graalpy")})
    return catalog


def select_solutions(names: list[str] | None = None) -> list[str]:
    catalog = solution_catalog()
    if not names or names == ["all"]:
        return list(catalog.values())
    catalog["tuned.reverse"] = "reversal.tuned:reverse"
    unknown = set(names) - catalog.keys() - {"base"}
    if unknown:
        raise ValueError(
            f"unknown solutions: {', '.join(sorted(unknown))}; choose base, {', '.join(catalog)}"
        )
    selected = []
    for name in names:
        if name == "base":
            selected.extend(
                spec for spec in catalog.values() if spec.startswith("reversal.solutions:")
            )
        else:
            selected.append(catalog[name])
    return list(dict.fromkeys(selected))


def dependency(spec: str) -> str | None:
    if spec == "reversal.tuned:reverse":
        spec = f"reversal.tuned:{sys.implementation.name}"
    return (
        "gmpy2"
        if spec
        in {
            "reversal.solutions:gmp_slicing",
            "reversal.solutions:gmp_bytes",
            "reversal.tuned:cpython",
            "reversal.tuned:pypy",
        }
        else None
    )


def unavailable_reason(spec: str) -> str | None:
    backend = dependency(spec)
    if backend and not GMP_SUPPORTED:
        return "GMP is unsupported on GraalPy in this study"
    if backend and find_spec(backend) is None:
        return "install GMP with uv sync --extra gmp"
    return None


def available_solutions(names: list[str] | None = None, *, announce: bool = True) -> list[str]:
    explicit = {
        spec
        for name in names or []
        if name not in {"all", "base"}
        for spec in select_solutions([name])
    }
    available = []
    for spec in select_solutions(names):
        reason = unavailable_reason(spec)
        if reason:
            if spec in explicit:
                raise ValueError(f"{spec}: {reason}")
            if announce:
                print(f"Skip {spec}: {reason}", file=sys.stderr)
        else:
            available.append(spec)
    return available


def load_solution(spec: str) -> Reversal:
    module, name = spec.split(":")
    return cast(Reversal, getattr(import_module(module), name))
