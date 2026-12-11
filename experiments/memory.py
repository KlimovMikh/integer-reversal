import gc
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from reversal.tuned import reverse
from reversal_tools.measurement import peak_rss_bytes, peak_rss_source
from reversal_tools.workloads import cases

DIGITS, INPUTS, CALLS, ROUNDS = 20000, 4, 100, 5


def record(phase):
    print(f"{phase:20} {peak_rss_bytes() / 2**20:10.2f} MiB", flush=True)


def worker(mode):
    workload = cases(DIGITS, INPUTS, 1729, "random")
    record("inputs ready")
    if mode.startswith("warm"):
        for i in range(CALLS):
            n, expected = workload[i % len(workload)]
            assert reverse(n) == expected
    record("after warmup")
    retained = []
    result = 0
    for step in range(ROUNDS):
        for i in range(CALLS):
            n, expected = workload[i % len(workload)]
            result = reverse(n)
            assert type(result) is int and result == expected
            if mode.endswith("retain"):
                retained.append(result)
        record(f"round {step + 1}")
    retained.clear()
    del result
    gc.collect()
    record("after release + GC")


def main():
    if len(sys.argv) > 1:
        worker(sys.argv[1])
        return
    print(sys.version)
    print(f"{DIGITS} digits; {CALLS} calls per round; {ROUNDS} rounds; source {peak_rss_source()}")
    print(
        "Peak RSS cannot fall after release; this is not current or auxiliary memory.", flush=True
    )
    for mode in ("cold-discard", "warm-discard", "warm-retain"):
        print(f"\n{mode}", flush=True)
        subprocess.run([sys.executable, str(Path(__file__).resolve()), mode], check=True)


if __name__ == "__main__":
    main()
