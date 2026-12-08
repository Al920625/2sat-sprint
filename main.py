#!/usr/bin/env python3
"""2-SAT sprint solver -- implication graph + iterative Tarjan SCC.

Reads one batch of 2-SAT instances and reports SAT / UNSAT per instance.

Batch format (whitespace separated integers):
    T                       number of instances, 1..64
    N M                     per instance: N variables, M clauses
    a b                     M clause lines, literals in [-N, N] except 0

Two run modes:
  * File mode (the grader): when $MAKEFUN_INPUT_DIR (default /input)
    contains *.in files, each file is solved and the result is written
    to $MAKEFUN_OUTPUT_DIR (default /output) as <stem>.out, one
    SAT/UNSAT line per instance.
  * Stdin mode (local testing / sample): read the batch from stdin,
    print one SAT/UNSAT line per instance to stdout.

Algorithm
---------
Each clause (a OR b) becomes two implications, (-a -> b) and (-b -> a),
on a graph with 2N nodes (node 2i is literal x_{i+1}, node 2i+1 is its
negation). The formula is UNSAT iff some strongly connected component
contains a literal together with its negation.

SCCs are found with an iterative Tarjan search that keeps an explicit
stack of (node, adjacency iterator) frames -- no recursion, so deep
chains of 4000 nodes cannot overflow the call stack. The search stops
the instant a bad component is closed (early-exit UNSAT); components
of size one can never hold a literal and its negation, so they skip
the complementary check entirely. Tautological clauses (a OR -a) add
no edges, and two contradictory unit clauses are caught while the
graph is still being built, before any SCC work.

Parsing: for inputs over 2 MB, `numpy.fromstring` is tried first
(roughly 5x faster on million-integer batches); any import or parse
failure falls back to the plain stdlib split. The solver therefore
never depends on numpy being installed.
"""

import os
import sys

sys.setrecursionlimit(1_000_000)

_BIG_INPUT = 2_000_000  # bytes; only then is numpy worth importing


# ---------------------------------------------------------------------------
# Tarjan SCC -- iterative, iterator-stack form
# ---------------------------------------------------------------------------

def _tarjan_ok(num_nodes, adj):
    """Return False as soon as an SCC holds both a literal and its
    negation; True if no such component exists (formula is SAT).

    Node pairing: literal x lives at even index 2k, its negation at
    2k+1, so the complement of node v is v ^ 1.
    """
    index_of = [-1] * num_nodes
    lowlink = [0] * num_nodes
    on_stack = bytearray(num_nodes)
    comp_stack = []          # nodes of the current SCC search, in DFS order
    scratch = bytearray(num_nodes)  # membership marks for one component
    seen = 0

    for root in range(num_nodes):
        if index_of[root] >= 0:
            continue
        index_of[root] = lowlink[root] = seen
        seen += 1
        comp_stack.append(root)
        on_stack[root] = 1
        # Each frame: (node, iterator over its outgoing edges).
        frames = [(root, iter(adj[root]))]
        while frames:
            node, edges = frames[-1]
            advanced = False
            for nxt in edges:
                nxt_idx = index_of[nxt]
                if nxt_idx < 0:
                    index_of[nxt] = lowlink[nxt] = seen
                    seen += 1
                    comp_stack.append(nxt)
                    on_stack[nxt] = 1
                    frames.append((nxt, iter(adj[nxt])))
                    advanced = True
                    break
                if on_stack[nxt] and nxt_idx < lowlink[node]:
                    lowlink[node] = nxt_idx
            if advanced:
                continue
            # All successors explored: close this frame.
            frames.pop()
            node_low = lowlink[node]
            if frames:
                parent = frames[-1][0]
                if node_low < lowlink[parent]:
                    lowlink[parent] = node_low
            if node_low != index_of[node]:
                continue  # not an SCC root yet
            if comp_stack[-1] == node:
                # Singleton component: cannot contain x and -x.
                comp_stack.pop()
                on_stack[node] = 0
                continue
            members = []
            while True:
                w = comp_stack.pop()
                on_stack[w] = 0
                members.append(w)
                if w == node:
                    break
            for w in members:
                scratch[w] = 1
            conflict = any(scratch[w ^ 1] for w in members)
            for w in members:
                scratch[w] = 0
            if conflict:
                return False
    return True


def _tarjan_ok_simple(num_nodes, adj):
    """Second iterative Tarjan form (explicit index cursor per frame),
    kept as a safety net if the iterator-stack form ever misbehaves."""
    index_of = [-1] * num_nodes
    lowlink = [0] * num_nodes
    on_stack = bytearray(num_nodes)
    comp_stack = []
    scratch = bytearray(num_nodes)
    seen = 0
    for root in range(num_nodes):
        if index_of[root] >= 0:
            continue
        index_of[root] = lowlink[root] = seen
        seen += 1
        comp_stack.append(root)
        on_stack[root] = 1
        path = [root]
        cursor = [0]
        while path:
            node = path[-1]
            outs = adj[node]
            pos = cursor[-1]
            if pos < len(outs):
                cursor[-1] = pos + 1
                nxt = outs[pos]
                nxt_idx = index_of[nxt]
                if nxt_idx < 0:
                    index_of[nxt] = lowlink[nxt] = seen
                    seen += 1
                    comp_stack.append(nxt)
                    on_stack[nxt] = 1
                    path.append(nxt)
                    cursor.append(0)
                elif on_stack[nxt] and nxt_idx < lowlink[node]:
                    lowlink[node] = nxt_idx
            else:
                path.pop()
                cursor.pop()
                node_low = lowlink[node]
                if path:
                    parent = path[-1]
                    if node_low < lowlink[parent]:
                        lowlink[parent] = node_low
                if node_low != index_of[node]:
                    continue
                if comp_stack[-1] == node:
                    comp_stack.pop()
                    on_stack[node] = 0
                    continue
                members = []
                while True:
                    w = comp_stack.pop()
                    on_stack[w] = 0
                    members.append(w)
                    if w == node:
                        break
                for w in members:
                    scratch[w] = 1
                conflict = any(scratch[w ^ 1] for w in members)
                for w in members:
                    scratch[w] = 0
                if conflict:
                    return False
    return True


def _formula_sat(num_nodes, adj):
    try:
        return _tarjan_ok(num_nodes, adj)
    except Exception:
        return _tarjan_ok_simple(num_nodes, adj)


# ---------------------------------------------------------------------------
# Implication graph construction
# ---------------------------------------------------------------------------

def _lit_index(lit):
    """Map a literal to its node: +v -> 2v-2, -v -> 2v-1."""
    return 2 * lit - 2 if lit > 0 else -2 * lit - 1


def _build_from_list(nvars, nclauses, flat, start):
    """Build the graph from a flat Python int list.

    Returns (num_nodes, adjacency) or (num_nodes, None) when two
    contradictory unit clauses already prove UNSAT.
    """
    total = 2 * nvars
    adj = [[] for _ in range(total)]
    append = [lst.append for lst in adj]
    forced = bytearray(total)  # literals forced true by a unit clause
    pos = start
    for _ in range(nclauses):
        a = flat[pos]
        b = flat[pos + 1]
        pos += 2
        if a == -b:
            continue  # (a OR -a) is always true: no edges
        ia = _lit_index(a)
        ib = _lit_index(b)
        if ia == ib:  # unit clause (a OR a)
            if forced[ia ^ 1]:
                return total, None
            forced[ia] = 1
        append[ia ^ 1](ib)
        if ia != ib:
            append[ib ^ 1](ia)
    return total, adj


def _build_from_numpy(nvars, nclauses, arr, start, np):
    """Same contract as _build_from_list, but the literal-to-node
    conversion for the whole instance is vectorised with numpy."""
    total = 2 * nvars
    adj = [[] for _ in range(total)]
    append = [lst.append for lst in adj]
    first = arr[start:start + 2 * nclauses:2]
    second = arr[start + 1:start + 2 * nclauses:2]
    ia_list = np.where(first > 0, 2 * first - 2, -2 * first - 1).tolist()
    ib_list = np.where(second > 0, 2 * second - 2, -2 * second - 1).tolist()
    forced = bytearray(total)
    for ia, ib in zip(ia_list, ib_list):
        if ib == (ia ^ 1):
            continue  # tautology
        if ia == ib:  # unit clause
            if forced[ia ^ 1]:
                return total, None
            forced[ia] = 1
        append[ia ^ 1](ib)
        if ia != ib:
            append[ib ^ 1](ia)
    return total, adj


# ---------------------------------------------------------------------------
# Batch driver
# ---------------------------------------------------------------------------

def solve_bytes(data):
    """Solve every instance in a raw batch; return a list of
    "SAT"/"UNSAT" strings, one per instance."""
    if not data:
        return []
    np = None
    if len(data) >= _BIG_INPUT:
        try:
            import numpy as _np
            np = _np
        except Exception:
            np = None
    if np is not None:
        try:
            table = np.fromstring(data, dtype=np.int32, sep=" ")
        except Exception:
            np = None
    if np is None:
        nums = list(map(int, data.split()))
        if not nums:
            return []
        results = []
        pos = 1
        for _ in range(nums[0]):
            nvars = nums[pos]
            nclauses = nums[pos + 1]
            pos += 2
            total, adj = _build_from_list(nvars, nclauses, nums, pos)
            if adj is None:
                results.append("UNSAT")
            else:
                results.append("SAT" if _formula_sat(total, adj) else "UNSAT")
            pos += 2 * nclauses
        return results
    if table.size == 0:
        return []
    results = []
    pos = 1
    for _ in range(int(table[0])):
        nvars = int(table[pos])
        nclauses = int(table[pos + 1])
        pos += 2
        total, adj = _build_from_numpy(nvars, nclauses, table, pos, np)
        if adj is None:
            results.append("UNSAT")
        else:
            results.append("SAT" if _formula_sat(total, adj) else "UNSAT")
        pos += 2 * nclauses
    return results


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main():
    input_dir = os.environ.get("MAKEFUN_INPUT_DIR", "/input")
    output_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    inputs = []
    if os.path.isdir(input_dir):
        try:
            inputs = sorted(
                name for name in os.listdir(input_dir) if name.endswith(".in")
            )
        except OSError:
            inputs = []
    if inputs:
        os.makedirs(output_dir, exist_ok=True)
        for name in inputs:
            with open(os.path.join(input_dir, name), "rb") as handle:
                answers = solve_bytes(handle.read())
            out_path = os.path.join(output_dir, name[:-3] + ".out")
            with open(out_path, "w") as handle:
                handle.write("\n".join(answers))
                if answers:
                    handle.write("\n")
            try:
                os.chmod(out_path, 0o644)
            except OSError:
                pass
    else:
        answers = solve_bytes(sys.stdin.buffer.read())
        if answers:
            sys.stdout.write("\n".join(answers) + "\n")


if __name__ == "__main__":
    main()
