"""Independent correctness checks for the 2-SAT solver.

- Brute force over all assignments for small N (exact).
- Reference Kosaraju SCC for larger N (independent implementation).
- Random batches across densities, plus hand-made edge cases.
"""
import itertools
import random
import subprocess
import sys

sys.path.insert(0, ".")
from main import solve_bytes  # noqa: E402


def brute(n, clauses):
    for vals in itertools.product([False, True], repeat=n):
        ok = True
        for a, b in clauses:
            la = vals[abs(a) - 1] if a > 0 else not vals[abs(a) - 1]
            lb = vals[abs(b) - 1] if b > 0 else not vals[abs(b) - 1]
            if not (la or lb):
                ok = False
                break
        if ok:
            return True
    return False


def kosaraju(n, clauses):
    nn = 2 * n
    g = [[] for _ in range(nn)]
    gr = [[] for _ in range(nn)]

    def idx(l):
        return 2 * (abs(l) - 1) + (1 if l < 0 else 0)

    for a, b in clauses:
        if a == -b:
            continue
        ia, ib = idx(a), idx(b)
        g[ia ^ 1].append(ib)
        gr[ib].append(ia ^ 1)
        if a != b:
            g[ib ^ 1].append(ia)
            gr[ia].append(ib ^ 1)
    seen = [False] * nn
    order = []
    for s in range(nn):
        if seen[s]:
            continue
        stack = [(s, 0)]
        seen[s] = True
        while stack:
            v, i = stack[-1]
            if i < len(g[v]):
                stack[-1] = (v, i + 1)
                w = g[v][i]
                if not seen[w]:
                    seen[w] = True
                    stack.append((w, 0))
            else:
                order.append(v)
                stack.pop()
    comp = [-1] * nn
    for s in reversed(order):
        if comp[s] >= 0:
            continue
        cid = comp[s] if comp[s] >= 0 else max(comp) + 1
        stack = [s]
        comp[s] = cid
        while stack:
            v = stack.pop()
            for w in gr[v]:
                if comp[w] < 0:
                    comp[w] = cid
                    stack.append(w)
    return all(comp[2 * i] != comp[2 * i + 1] for i in range(n))


def run_solver(nums):
    text = " ".join(map(str, nums))
    return solve_bytes(text.encode())


def batch_nums(instances):
    nums = [len(instances)]
    for n, clauses in instances:
        nums += [n, len(clauses)]
        for a, b in clauses:
            nums += [a, b]
    return nums


def main():
    rng = random.Random(12345)
    # hand-made edge cases
    edge = [
        (1, [(1, 1)]),            # SAT (unit +)
        (1, [(-1, -1)]),          # SAT (unit -)
        (1, [(1, 1), (-1, -1)]),  # UNSAT
        (1, [(1, -1)]),           # SAT (tautology)
        (2, [(1, 2), (1, -2), (-1, 2), (-1, -2)]),  # UNSAT (sample 2)
        (3, [(1, 2), (-1, 3), (-2, -3), (2, 3)]),   # SAT (sample 1)
        (2, [(1, 1), (2, 2)]),   # SAT
        (2, [(1, 2), (-1, -2)]),  # SAT (x != y)
        (5, []),                  # SAT (no clauses)
        (3, [(1, 2), (2, 3), (1, 3), (-1, -2), (-2, -3), (-1, -3)]),
    ]
    got = run_solver(batch_nums(edge))
    for (n, cl), g in zip(edge, got):
        want = "SAT" if brute(n, cl) else "UNSAT"
        assert g == want, f"edge case n={n} {cl}: got {g} want {want}"
    print(f"edge cases OK ({len(edge)})")

    # random small N vs brute force
    n_checked = 0
    for trial in range(400):
        n = rng.randint(1, 10)
        m = rng.randint(0, 30)
        clauses = []
        for _ in range(m):
            a = rng.randint(1, n) * rng.choice([1, -1])
            b = rng.randint(1, n) * rng.choice([1, -1])
            clauses.append((a, b))
        got = run_solver(batch_nums([(n, clauses)]))[0]
        want = "SAT" if brute(n, clauses) else "UNSAT"
        assert got == want, f"brute mismatch n={n} {clauses}: got {got} want {want}"
        n_checked += 1
    print(f"random small-N vs brute force OK ({n_checked})")

    # random medium/large N vs Kosaraju
    for trial in range(60):
        n = rng.choice([50, 200, 500, 2000])
        ratio = rng.choice([0.2, 0.5, 1.0, 2.0, 4.0, 6.0])
        m = min(12000, int(n * ratio))
        clauses = [
            (rng.randint(1, n) * rng.choice([1, -1]),
             rng.randint(1, n) * rng.choice([1, -1]))
            for _ in range(m)
        ]
        got = run_solver(batch_nums([(n, clauses)]))[0]
        want = "SAT" if kosaraju(n, clauses) else "UNSAT"
        assert got == want, f"kosaraju mismatch trial {trial} n={n} m={m}"
    print("random medium/large-N vs Kosaraju OK (60)")

    # batch of 64 mixed instances, cross-checked with Kosaraju
    insts = []
    for _ in range(64):
        n = rng.randint(1, 2000)
        m = rng.randint(1, 12000)
        insts.append((n, [
            (rng.randint(1, n) * rng.choice([1, -1]),
             rng.randint(1, n) * rng.choice([1, -1]))
            for _ in range(m)
        ]))
    got = run_solver(batch_nums(insts))
    for (n, cl), g in zip(insts, got):
        want = "SAT" if kosaraju(n, cl) else "UNSAT"
        assert g == want, "batch-64 mismatch"
    print("batch of 64 mixed instances OK")
    print("ALL CORRECTNESS CHECKS PASSED")


if __name__ == "__main__":
    main()
