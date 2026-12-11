import math

import pytest

from reversal import Reversal
from reversal_tools.discovery import (
    available_solutions,
    load_solution,
    select_solutions,
    unavailable_reason,
)


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "--solution", action="append", help="solution name; repeat to select several (default: all)"
    )
    parser.addoption("--run-stress", action="store_true", help="enable bounded stress workloads")
    parser.addoption("--stress-seconds", type=float, default=60.0, help="per-solution time budget")
    parser.addoption(
        "--stress-scale", type=int, default=1, help="positive stress workload multiplier"
    )


def pytest_configure(config: pytest.Config) -> None:
    budget = float(config.getoption("--stress-seconds"))
    if not math.isfinite(budget) or budget <= 0:
        raise pytest.UsageError("--stress-seconds must be finite and positive")
    if config.getoption("--stress-scale") < 1:
        raise pytest.UsageError("--stress-scale must be positive")


def pytest_generate_tests(metafunc: pytest.Metafunc) -> None:
    if "solution_spec" in metafunc.fixturenames:
        names = metafunc.config.getoption("--solution") or ["all"]
        try:
            specs = select_solutions(names)
            available_solutions(names, announce=False)
        except ValueError as error:
            raise pytest.UsageError(str(error)) from error
        metafunc.parametrize("solution_spec", specs)


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    if not config.getoption("--run-stress"):
        for item in items:
            if "stress" in item.keywords:
                item.add_marker(pytest.mark.skip(reason="enable with --run-stress"))


@pytest.fixture
def solution(solution_spec: str) -> Reversal:
    reason = unavailable_reason(solution_spec)
    if reason:
        pytest.skip(reason)
    return load_solution(solution_spec)
