import json
import subprocess
import sys
from pathlib import Path

import pytest

from reversal import Reversal

PREPARATION_SECONDS_PER_SCALE = 30


@pytest.mark.stress
def test_stress(solution: Reversal, solution_spec: str, pytestconfig: pytest.Config) -> None:
    budget = float(pytestconfig.getoption("--stress-seconds"))
    scale = int(pytestconfig.getoption("--stress-scale"))

    completed = subprocess.run(
        [
            sys.executable,
            str(Path(__file__).with_name("stress_worker.py")),
            solution_spec,
            str(scale),
        ],
        capture_output=True,
        text=True,
        timeout=budget + PREPARATION_SECONDS_PER_SCALE * scale,
        check=True,
    )

    result = json.loads(completed.stdout)
    assert result["seconds"] <= budget, (
        f"{solution_spec}: {result['seconds']:.3f}s exceeds {budget:.3f}s for "
        f"{result['calls']} calls"
    )
