import subprocess
from pathlib import Path

import pytest

from benchmarks import report
from reversal_tools import discovery, terminal


def test_base_selection_has_no_foreign_policies() -> None:
    specs = discovery.select_solutions(["base", "tuned.reverse", "slicing"])
    expected = {
        f"reversal.solutions:{name}"
        for name in ("arithmetic", "chunked", "slicing", "gmp_slicing", "gmp_bytes")
    }
    assert set(specs) == expected | {"reversal.tuned:reverse"}
    assert len(specs) == len(set(specs))


def test_base_skips_unavailable_but_explicit_selection_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        discovery, "unavailable_reason", lambda spec: "no GMP" if "gmp_" in spec else None
    )
    assert set(discovery.available_solutions(["base", "tuned.reverse"], announce=False)) == {
        "reversal.solutions:arithmetic",
        "reversal.solutions:chunked",
        "reversal.solutions:slicing",
        "reversal.tuned:reverse",
    }
    with pytest.raises(ValueError, match="no GMP"):
        discovery.available_solutions(["base", "gmp_slicing"], announce=False)
    with pytest.raises(ValueError, match="unknown solutions"):
        discovery.select_solutions(["base", "unknown"])


@pytest.mark.parametrize("quick", [False, True])
def test_multi_vm_measurement_options(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, quick: bool
) -> None:
    commands: list[list[str]] = []
    vms = iter(terminal.VMS)

    def probe(*args, **kwargs):
        vm = next(vms)
        return subprocess.CompletedProcess(args[0], 0, stdout=f"{vm} 3 12 3.12.16\n")

    def run(command, base, env, timeout):
        assert base == tmp_path
        assert str(tmp_path / "src") in env["PYTHONPATH"]
        commands.append(command)
        Path(command[command.index("-o") + 1]).write_text("{}")

    monkeypatch.setattr(terminal, "checkout", lambda: tmp_path)
    monkeypatch.setattr(terminal.subprocess, "run", probe)
    monkeypatch.setattr(terminal, "run", run)
    monkeypatch.setattr(report, "report", lambda paths, plot: None)
    args = terminal.parser().parse_args(
        [
            "bench",
            "--vm",
            "all",
            "--solution",
            "base",
            "--solution",
            "tuned.reverse",
            "--sizes",
            "10",
            "1000",
            "--inputs",
            "4",
            "--pattern",
            "random",
            "--seed",
            "92734",
            "--processes",
            "3",
            "--output",
            str(tmp_path / "out"),
            *(["--quick"] if quick else []),
        ]
    )
    assert terminal.execute(args, []) == 0
    assert len(commands) == 6
    for command in commands:
        assert command[command.index("--inputs") + 1] == "4"
        assert command[command.index("--pattern") + 1] == "random"
        assert command[command.index("--seed") + 1] == "92734"
        processes = [command[i + 1] for i, value in enumerate(command) if value == "--processes"]
        assert processes[-1] == ("1" if quick else "3")
        assert command.count("--solution") == 2
        assert command[command.index("--solution") + 1] == "base"
    assert len(list((tmp_path / "out").glob("*.json"))) == 6


@pytest.mark.parametrize("option", ["--inputs", "--processes"])
def test_measurement_counts_must_be_positive(option: str) -> None:
    with pytest.raises(SystemExit) as error:
        terminal.parser().parse_args(["bench", option, "0"])
    assert error.value.code == 2


@pytest.mark.parametrize("failure", [None, "worker", "report"])
def test_rerun_publication_preserves_previous_results_on_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, failure: str | None
) -> None:
    output = tmp_path / "out"
    output.mkdir()
    previous = output / "cpython-time.json"
    previous.write_text("previous timing")
    obsolete = output / "pypy-memory.json"
    obsolete.write_text("previous memory")
    note = output / "notes.txt"
    note.write_text("keep this")

    def probe(*args, **kwargs):
        return subprocess.CompletedProcess(args[0], 0, stdout="cpython 3 12 3.12.16\n")

    def run(command, base, env, timeout):
        if failure == "worker" and command[2] == "benchmarks.memory":
            raise subprocess.CalledProcessError(1, command)
        Path(command[command.index("-o") + 1]).write_text("new measurement")

    def summarize(paths, plot):
        if failure == "report":
            raise ValueError("cannot report")

    monkeypatch.setattr(terminal, "checkout", lambda: tmp_path)
    monkeypatch.setattr(terminal.subprocess, "run", probe)
    monkeypatch.setattr(terminal, "run", run)
    monkeypatch.setattr(report, "report", summarize)
    args = terminal.parser().parse_args(["bench", "--vm", "cpython", "--output", str(output)])
    assert terminal.execute(args, []) == (1 if failure else 0)
    assert note.read_text() == "keep this"
    if failure:
        assert previous.read_text() == "previous timing"
        assert obsolete.read_text() == "previous memory"
        assert set(output.iterdir()) == {previous, obsolete, note}
    else:
        assert previous.read_text() == "new measurement"
        assert not obsolete.exists()
        assert (output / "cpython-memory.json").read_text() == "new measurement"
    assert not list(output.glob(".run-*"))
