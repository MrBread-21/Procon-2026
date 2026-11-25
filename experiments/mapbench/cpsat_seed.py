"""Lộ trình gợi ý cho solver C++ từ CP-SAT (orienteering nhiều xe + phủ đủ loại, bỏ qua xăng/giao thông).

python -X utf8 experiments/mapbench/cpsat_seed.py <thư mục chạy có problem.txt + state_XX.txt> --map real_old_M_Q03 \
    --days 7,8 --cp-seconds 5 --budget-ms 6000 [--bin cpp/hexudon_cs.exe]

Với mỗi ngày: CP-SAT từ vị trí đầu ngày ra thứ tự điểm ghé từng xe tuần tra -> seed_XX.txt -> `hexudon_cs day
--seed-routes` (nửa số luồng SA bắt đầu từ đó). In: gốc (không seed) / CP-SAT / có seed.
"""

import argparse
import json
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from hexudon.cpp_bridge import DEFAULT_FLAGS  # noqa: E402
from hexudon.ilp_bound import shortest_costs  # noqa: E402
from hexudon.model import Board  # noqa: E402


def day_routes(board, starts, steps, seconds=5.0, workers=4, brands=True, hint=None):
    """(giá trị, [[ô điểm bán theo thứ tự] cho từng xe]) hoặc (None, None) nếu không có lời giải trong hạn."""
    from ortools.sat.python import cp_model

    spots = [s["pos"] for s in board.spots]
    stocks = [s["stocks"] for s in board.spots]
    n, cars = len(spots), len(starts)
    rows = [shortest_costs(board, pos) for pos in spots]
    far = 10 ** 9
    dist = [[rows[i].get(spots[j], far) for j in range(n)] for i in range(n)]
    begin = [[shortest_costs(board, start).get(spots[j], far) for j in range(n)] for start in starts]
    model = cp_model.CpModel()
    visit = [[None] * n for _ in range(cars)]
    arcvars = []
    for k in range(cars):
        arcs, terms, named = [], [], {}
        depot = n
        idle = model.NewBoolVar(f"idle{k}")
        arcs.append((depot, depot, idle))
        for i in range(n):
            skip = model.NewBoolVar(f"skip{k}_{i}")
            arcs.append((i, i, skip))
            visit[k][i] = skip.Not()
            if begin[k][i] > steps:
                model.Add(skip == 1)
                continue
            lit = model.NewBoolVar(f"s{k}_{i}")
            arcs.append((depot, i, lit))
            named[(depot, i)] = lit
            if begin[k][i]:
                terms.append((begin[k][i], lit))
            lit = model.NewBoolVar(f"e{k}_{i}")
            arcs.append((i, depot, lit))
            named[(i, depot)] = lit
            for j in range(n):
                if i != j and dist[i][j] <= steps and begin[k][j] <= steps:
                    lit = model.NewBoolVar(f"x{k}_{i}_{j}")
                    arcs.append((i, j, lit))
                    named[(i, j)] = lit
                    terms.append((dist[i][j], lit))
        model.AddCircuit(arcs)
        model.Add(sum(c * l for c, l in terms) <= steps)
        arcvars.append(named)
    gains = []
    for i in range(n):
        count = sum(visit[k][i] for k in range(cars))
        if stocks[i] >= cars:
            gains.append(count)
        else:
            y = model.NewIntVar(0, stocks[i], f"y{i}")
            model.Add(y <= count)
            gains.append(y)
    if brands:
        for brand in {s["brand"] for s in board.spots}:
            model.Add(sum(visit[k][i] for k in range(cars) for i in range(n)
                          if board.spots[i]["brand"] == brand) >= 1)
    model.Maximize(sum(gains))
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = seconds
    solver.parameters.num_workers = workers
    solver.parameters.linearization_level = 2
    status = solver.Solve(model)
    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return None, None
    routes = []
    for k in range(cars):
        nxt = {i: j for (i, j), lit in arcvars[k].items() if solver.Value(lit)}
        route, cur = [], nxt.get(n)
        while cur is not None and cur != n and len(route) <= n:
            route.append(spots[cur])
            cur = nxt.get(cur)
        routes.append(route)
    return int(solver.ObjectiveValue()), routes


def read_state(path):
    lines = Path(path).read_text(encoding="utf-8").splitlines()
    kinds = [int(x) for x in lines[1].split()[1:]]
    pos = [int(l.split()[1]) for l in lines if l.startswith("agent")]
    return kinds, pos


def score_of(path):
    line = next(l for l in Path(path).read_text(encoding="utf-8").splitlines() if l.startswith("score"))
    return int(line.split()[2])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("run")
    parser.add_argument("--map", required=True)
    parser.add_argument("--days", default="7,8")
    parser.add_argument("--cp-seconds", type=float, default=5.0)
    parser.add_argument("--cp-workers", type=int, default=4)
    parser.add_argument("--budget-ms", type=int, default=6000)
    parser.add_argument("--threads", type=int, default=4)
    parser.add_argument("--bin", default=str(ROOT / "cpp/hexudon_cs.exe"))
    parser.add_argument("--seeds", default="1")
    args = parser.parse_args()
    run = Path(args.run)
    cfg = json.loads((ROOT / "experiments/mapbench/maps" / f"{args.map}.json").read_text(encoding="utf-8-sig"))
    board = Board.from_dict(cfg)
    work = ROOT / "experiments/mapbench/work/cpsat_seed"
    work.mkdir(parents=True, exist_ok=True)
    for d in [int(x) for x in args.days.split(",")]:
        state = run / f"state_{d:02d}.txt"
        kinds, pos = read_state(state)
        starts = [p for p, k in zip(pos, kinds) if k == 0]
        t = time.time()
        value, routes = day_routes(board, starts, cfg["daySteps"][d - 1], args.cp_seconds, args.cp_workers)
        cp_secs = time.time() - t
        seed = work / f"seed_{d:02d}.txt"
        seed.write_text("\n".join(" ".join(map(str, r)) for r in routes or []) + "\n", encoding="utf-8")
        row = [f"ngày {d}: CP-SAT {value} ({cp_secs:.1f} s)"]
        for s in args.seeds.split(","):
            for name, extra in (("base", []), ("seed", ["--seed-routes", str(seed)])):
                out = work / f"out_{d:02d}_{name}_{s}.txt"
                out.unlink(missing_ok=True)
                cache = work / f"cache_{name}_{s}.bin"
                if (run / "cache.bin").exists():
                    cache.write_bytes((run / "cache.bin").read_bytes())
                    Path(str(cache) + ".mode").write_bytes((run / "cache.bin.mode").read_bytes())
                subprocess.run([args.bin, "day", str(run / "problem.txt"), str(state), str(out), "--budget-ms",
                                str(args.budget_ms), "--threads", str(args.threads), "--cache", str(cache), *DEFAULT_FLAGS, "--seed", s,
                                *extra], capture_output=True)
                row.append(f"{name} s{s} {score_of(out) if out.exists() else 'lỗi'}")
        print(" | ".join(row), flush=True)


if __name__ == "__main__":
    main()
