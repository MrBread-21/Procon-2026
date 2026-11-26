"""Đo theo ngày: SA của `day` còn bỏ sót bao nhiêu suất khi giải lại chính xác lộ trình MỘT xe (các xe khác giữ nguyên).

python -X utf8 experiments/mapbench/day_polish.py --work experiments/mapbench/work/fin_M_1m --maps "real_old_M_*" [--cars 1|2]

Mỗi ngày đã chạy của bộ đo (state_XX.txt + cpp_XX.txt trong thư mục work của run_day_bench):
- Giữ nguyên các xe khác; với từng xe tuần tra (hoặc từng cặp xe nếu --cars 2) không đổ xăng trong ngày, giải bằng
  CP-SAT bài orienteering từ ô đầu tới **đúng ô cuối cũ**, tổng bước <= quỹ ngày, tổng xăng <= xăng đầu ngày, bắt buộc
  ghé các điểm của loại mà chỉ xe đó phục vụ hôm nay, chỉ tính điểm còn kho sau các xe khác.
- Dựng lệnh theo đường ngắn nhất, chạy simulator cả ngày; nhận nếu hợp lệ, loại hôm nay không giảm, suất tăng,
  ô cuối giữ nguyên và xăng cuối không ít hơn (không làm hại các ngày sau).
In: suất hôm nay của `day`, suất sau khi giải lại, theo từng ngày và tổng.
"""

import argparse
from heapq import heappop, heappush
import itertools
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from hexudon.cpp_bridge import read_actions  # noqa: E402
from hexudon.model import Agent, Board, State  # noqa: E402
from hexudon.simulator import simulate_day  # noqa: E402

MAPS = ROOT / "experiments/mapbench/maps"
LOOSE = False  # --ignore-fuel: cận trên, bỏ ràng buộc xăng (xe nào cũng được giải lại)


def read_state(path):
    """state_XX.txt (định dạng cpp_bridge.state_text) -> (ngày 0-based, State)."""
    lines = Path(path).read_text(encoding="utf-8").split("\n")
    it = iter(lines)
    day = int(next(it).split()[1])
    kinds = [int(x) for x in next(it).split()[1:]]
    agents, brands, traffic = [], set(), {}
    for line in it:
        parts = line.split()
        if not parts:
            continue
        if parts[0] == "agent":
            agents.append(Agent(kinds[len(agents)], int(parts[1]), int(parts[2])))
        elif parts[0] == "brands":
            brands = {int(x) for x in parts[1:]}
        elif parts[0] == "traffic":
            for _ in range(int(parts[1])):
                pos, level = next(it).split()
                traffic[int(pos)] = int(level)
        elif parts[0] in ("stay1", "stay2"):
            for _ in range(int(parts[1])):
                next(it)
    return day, State(agents, traffic, brands, 0, 0, [], day)


def walk(board, state, commands, start):
    """Các ô xe đi qua (kể cả ô đầu) theo thứ tự, và xăng tiêu."""
    pos, cells, fuel = start, [start], 0
    for c in commands:
        if c >= 0:
            fuel += board.cost(pos, state.traffic)[1]
            pos = board.neighbor(pos, c)
            cells.append(pos)
    return cells, fuel


def dijkstra(board, traffic, source):
    """Đường ít bước nhất từ source (chi phí rời ô theo địa hình ô đang đứng); hoà thì ít xăng hơn."""
    best = {source: (0, 0)}
    prev = {source: None}
    heap = [(0, 0, source)]
    while heap:
        steps, fuel, u = heappop(heap)
        if best.get(u) != (steps, fuel):
            continue
        dur, use = board.cost(u, traffic)
        for direction, v in board.neighbors(u):
            cand = (steps + dur, fuel + use)
            if v not in best or cand < best[v]:
                best[v], prev[v] = cand, (u, direction)
                heappush(heap, (cand[0], cand[1], v))
    return best, prev


def path_moves(prev, target):
    moves = []
    while prev[target] is not None:
        u, direction = prev[target]
        moves.append(direction)
        target = u
    return moves[::-1]


def solve_cars(board, state, steps, free, base_cells, fixed_counts, must_brand, seconds):
    """(Gợi ý cho CP-SAT: thứ tự ghé điểm của lộ trình gốc, nên lời giải không kém bài gốc.)"""
    """Orienteering cho các xe `free` (cùng lúc), ô đầu/cuối cố định. Trả {car: [lệnh]} hoặc None."""
    from ortools.sat.python import cp_model

    spots = {s["pos"]: s for s in board.spots}
    starts = {k: base_cells[k][0] for k in free}
    ends = {k: base_cells[k][-1] for k in free}
    # điểm còn kho cho các xe free (sau các xe khác): fixed_counts[pos] lượt của xe khác
    avail = [p for p, s in spots.items() if fixed_counts.get(p, 0) < s["stocks"]]
    nodes = sorted(set(avail) | set(starts.values()) | set(ends.values()))
    table = {p: dijkstra(board, state.traffic, p) for p in nodes}
    model = cp_model.CpModel()
    visit, skips = {}, {}
    arcs_of = {}
    for k in free:
        s_node, e_node = ("S", k), ("E", k)
        names = [s_node, e_node] + [p for p in avail if p not in (starts[k], ends[k])]
        index = {n: i for i, n in enumerate(names)}
        cell = lambda n, k=k, s_node=s_node, e_node=e_node: starts[k] if n == s_node else ends[k] if n == e_node else n
        arcs, step_terms, fuel_terms = [], [], []
        lits = {}
        back = model.NewBoolVar("")
        model.Add(back == 1)
        arcs.append((index[e_node], index[s_node], back))
        for n in names[2:]:
            skip = model.NewBoolVar("")
            arcs.append((index[n], index[n], skip))
            visit[(k, n)] = skip.Not()
            skips[(k, n)] = skip
        for a in names:
            if a == e_node:
                continue
            dist_a = table[cell(a)][0]
            for b in names:
                if b == s_node or b == a:
                    continue
                d = dist_a.get(cell(b))
                if d is None or d[0] > steps:
                    continue
                lit = model.NewBoolVar("")
                arcs.append((index[a], index[b], lit))
                lits[(a, b)] = lit
                step_terms.append((d[0], lit))
                fuel_terms.append((d[1], lit))
        model.AddCircuit(arcs)
        model.Add(sum(c * l for c, l in step_terms) <= steps)
        if state.agents[k].kind == 0 and not LOOSE:
            model.Add(sum(c * l for c, l in fuel_terms) <= state.agents[k].fuel)
        arcs_of[k] = (names, lits, cell)
        # gợi ý: thứ tự ghé lần đầu các điểm (trong names) của lộ trình gốc
        order, seen = [], set()
        for p in base_cells[k][1:-1]:
            if p in index and p not in seen and p not in (starts[k], ends[k]):
                seen.add(p)
                order.append(p)
        chain = [s_node] + order + [e_node]
        on = set(zip(chain, chain[1:]))
        for key, lit in lits.items():
            model.AddHint(lit, key in on)
        for n in names[2:]:
            model.AddHint(skips[(k, n)], n not in seen)
    # mỗi điểm: tổng lượt xe free <= kho còn lại
    for p in avail:
        users = [visit[(k, p)] for k in free if (k, p) in visit]
        if users:
            model.Add(sum(users) <= spots[p]["stocks"] - fixed_counts.get(p, 0))
    # loại chỉ các xe free phục vụ hôm nay: vẫn phải có
    for brand in must_brand:
        opts = [visit[(k, p)] for k in free for p in avail if (k, p) in visit and spots[p]["brand"] == brand]
        fixed = [p for k in free for p in (starts[k], ends[k]) if p in spots and spots[p]["brand"] == brand]
        if not fixed:
            if not opts:
                return None
            model.Add(sum(opts) >= 1)
    model.Maximize(sum(visit.values()))
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = seconds
    solver.parameters.num_workers = 4
    if solver.Solve(model) not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return None
    plans = {}
    for k in free:
        names, lits, cell = arcs_of[k]
        nxt = {a: b for (a, b), lit in lits.items() if solver.Value(lit)}
        cur, moves, used = ("S", k), [], 0
        while cur != ("E", k):
            b = nxt[cur]
            moves += path_moves(table[cell(cur)][1], cell(b))
            used += table[cell(cur)][0][cell(b)][0]
            cur = b
        plans[k] = moves + ([-(steps - used)] if steps > used else [])
    return plans


def day_score(board, state, actions, steps):
    if LOOSE:  # xăng vô hạn (cả bình đầy khi gặp xe tiếp tế) để simulator không loại bài
        from copy import deepcopy
        state, board = deepcopy(state), deepcopy(board)
        board.fuel_limit = 10 ** 6
        for a in state.agents:
            a.fuel = 10 ** 6
    r = simulate_day(board, state, actions, steps)
    if not r.valid:
        return None, None
    return (r.state.daily_sum - state.daily_sum, r.state.portions - state.portions), r.state


def polish_day(board, state, actions, steps, group, seconds):
    base, after = day_score(board, state, actions, steps)
    cells = [walk(board, state, a, ag.pos)[0] for a, ag in zip(actions, state.agents)]
    # xe nào đứng chung ô với xe tiếp tế lúc nào đó (đổ xăng) thì không đụng
    trace = simulate_day(board, state, actions, steps, record=True).trace
    supply = [i for i, a in enumerate(state.agents) if a.kind == 1]
    refuel = {i for frame in trace for i, p in enumerate(frame["positions"])
              if state.agents[i].kind == 0 and any(frame["positions"][s] == p for s in supply)}
    patrols = [i for i, a in enumerate(state.agents) if a.kind == 0 and (LOOSE or i not in refuel)]
    spots = {s["pos"]: s for s in board.spots}
    best_actions, best = actions, base
    for free in itertools.combinations(patrols, group):
        visits = {i: {p for p in cells[i] if p in spots} for i in range(len(actions))}
        counts = {}
        for i in range(len(actions)):
            if i in free or state.agents[i].kind != 0:
                continue
            for p in visits[i]:
                counts[p] = counts.get(p, 0) + 1
        others = {spots[p]["brand"] for i in range(len(actions)) if i not in free for p in visits[i]}
        mine = {spots[p]["brand"] for i in free for p in visits[i]}
        plans = solve_cars(board, state, steps, free, cells, counts, mine - others, seconds)
        if not plans:
            continue
        trial = [plans.get(i, best_actions[i]) for i in range(len(actions))]
        score, result = day_score(board, state, trial, steps)
        if score is None or score <= best:
            continue
        if any(result.agents[i].pos != after.agents[i].pos or (not LOOSE and result.agents[i].fuel < after.agents[i].fuel)
               for i in free):
            continue
        best_actions, best = trial, score
        cells = [walk(board, state, a, ag.pos)[0] for a, ag in zip(best_actions, state.agents)]
    return base, best


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--work", required=True)
    parser.add_argument("--maps", default="real_old_M_*")
    parser.add_argument("--cars", type=int, default=1)
    parser.add_argument("--seconds", type=float, default=3.0)
    parser.add_argument("--ignore-fuel", action="store_true", help="Cận trên: bỏ ràng buộc xăng")
    args = parser.parse_args()
    global LOOSE
    LOOSE = args.ignore_fuel
    total_base = total_best = 0
    for folder in sorted(Path(args.work).glob(args.maps)):
        cfg = json.loads((MAPS / f"{folder.name}.json").read_text(encoding="utf-8-sig"))
        players = cfg.get("players", 1) or 1
        board = Board.from_dict(dict(cfg, busyThreshold=cfg["busyThreshold"] * players,
                                     jammedThreshold=cfg["jammedThreshold"] * players))
        row = []
        started = time.time()
        for d in range(len(board.day_steps)):
            sp, cp = folder / f"state_{d + 1:02d}.txt", folder / f"cpp_{d + 1:02d}.txt"
            if not sp.exists() or not cp.exists():
                continue
            _, state = read_state(sp)
            actions = read_actions(cp, len(state.agents))
            base, best = polish_day(board, state, actions, board.day_steps[d], args.cars, args.seconds)
            if base is None:
                row.append("lỗi")
                continue
            total_base += base[1]
            total_best += best[1]
            row.append(f"{base[1]}" + (f"+{best[1] - base[1]}" if best[1] > base[1] else ""))
        print(f"{folder.name:16} {' '.join(row)}  [{time.time() - started:.0f} s]", flush=True)
    print(f"tổng suất: day {total_base}, giải lại {total_best} (+{total_best - total_base})")


if __name__ == "__main__":
    main()
