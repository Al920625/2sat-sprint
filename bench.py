"""Benchmark the 2-SAT solver at (near-)maximum spec sizes.

Generates random batches, times both the in-process solver and the full
`python3 main.py` subprocess (incl. interpreter start-up, like the grader),
and cross-checks results against the Kosaraju reference in verify.py.

Usage: python3 bench.py [--quick]
"""
import random
import subprocess
import sys
import time

sys.path.insert(0, ".")
from main import solve_bytes  # noqa: E402
from verify import kosaraju  # noqa: E402


def gen_batch(n, m, count, seed, sat_bias=None):
    rng = random.Random(seed)
    insts = []
    for _ in range(count):
        clauses = []
        for _ in range(m):
            a = rng.randint(1, n) * rng.choice((1, -1))
            b = rng.randint(1, n) * rng.choice((1, -1))
            clauses.append((a, b))
        insts.append((n, clauses))
    return insts


def to_text(insts):
    parts = [str(len(insts))]
    for n, clauses in insts:
        parts.append(f"{n} {len(clauses)}")
        for a, b in clauses:
            parts.append(f"{a} {b}")
    return "\n".join(parts) + "\n"


def to_nums(insts):
    nums = [len(insts)]
    for n, clauses in insts:
        nums += [n, len(clauses)]
        for a, b in clauses:
            nums += [a, b]
    return nums


def bench_case(name, insts, check=True):
    text = to_text(insts)
    t0 = time.perf_counter()
    got = solve_bytes(text.encode())
    t1 = time.perf_counter()
    # full subprocess run (stdin mode), like the grader's per-case run
    t2 = time.perf_counter()
    p = subprocess.run([sys.executable, "main.py"], input=text.encode(),
                       capture_output=True)
    t3 = time.perf_counter()
    sub = [l for l in p.stdout.decode().splitlines() if l.strip()]
    assert p.returncode == 0, p.stderr.decode()[-500:]
    assert sub == got, f"subprocess output differs in {name}"
    if check:
        for (n, cl), g in zip(insts, got):
            want = "SAT" if kosaraju(n, cl) else "UNSAT"
            assert g == want, f"wrong answer in {name}"
    n_sat = got.count("SAT")
    print(f"{name:38s} in-proc {t1-t0:6.3f}s  subprocess {t3-t2:6.3f}s"
          f"  SAT {n_sat}/{len(insts)}")
    return t3 - t2


def main():
    quick = "--quick" in sys.argv
    print("== 2-SAT benchmark (this VM: CPython 3.12, grader uses 3.13, 1 CPU cap) ==")
    print("Cap per hidden test: 0.75 s wall clock, one run = one batch file.")
    cases = [
        ("sample-size: 2 inst, tiny", gen_batch(3, 4, 2, 1)),
        ("64x N=100 M=600 (ratio 6)", gen_batch(100, 600, 64, 2)),
        ("64x N=500 M=3000 (ratio 6)", gen_batch(500, 3000, 64, 3)),
        ("64x N=2000 M=2000 (ratio 1)", gen_batch(2000, 2000, 64, 4)),
        ("64x N=2000 M=6000 (ratio 3)", gen_batch(2000, 6000, 64, 5)),
        ("64x N=2000 M=12000 (ratio 6, MAX)", gen_batch(2000, 12000, 64, 6)),
        ("1x N=2000 M=12000 (single max)", gen_batch(2000, 12000, 1, 7)),
        ("64x N=2000 M=12000, sparse-ish r=0.5",
         gen_batch(2000, 1000, 64, 8)),
    ]
    if quick:
        cases = cases[:4]
    worst = 0.0
    for name, insts in cases:
        worst = max(worst, bench_case(name, insts, check=not quick))
    print(f"\nWorst subprocess time: {worst:.3f}s (cap 0.75s)")
    print("Done.")


if __name__ == "__main__":
    main()
