"""Cận trên Q chặt hơn bằng CP-SAT: bài orienteering nhiều xe tuần tra cho từng ngày.

Với mỗi ngày d (quỹ T step), mọi kế hoạch hợp lệ của đội đều cho mỗi xe tuần tra một đường đi
ghé một tập điểm theo thứ tự, tổng thời gian <= T. Bài nới lỏng dưới đây vì vậy có giá trị tối ưu
không nhỏ hơn số suất thật của ngày đó:

- thời gian giữa hai điểm = Dijkstra trên đường luôn thông (chi phí theo ô nguồn, đúng như luật);
  giao thông thật chỉ làm chi phí tăng. Điểm nằm trên đường đi cũng được tính vì ma trận là
  bao đóng metric: ghé thêm điểm m trên đường ngắn nhất i -> j không tốn thêm thời gian;
- ngày 1 xuất phát tại vị trí thật; ngày >= 2 xuất phát tự do tại điểm đầu tiên ở thời điểm 0
  (mọi vị trí thật p đều tốn d(p, a) >= 0 để tới điểm đầu a);
- bỏ ràng buộc nhiên liệu và xe tiếp tế;
- số suất ngày = Σ_điểm min(kho, số xe ghé điểm), mỗi xe thu mỗi điểm tối đa 1 lần/ngày.

Lấy BestObjectiveBound của CP-SAT: cận trên hợp lệ kể cả khi bộ giải dừng trước khi chứng minh
tối ưu. Tổng các ngày là cận trên Q toàn trận; trần cuối cùng = min(trần route cũ, tổng này).
Ngày >= 2 các xe giống nhau nên thêm phá đối xứng (số điểm ghé giảm dần theo chỉ số xe).
"""

import hashlib
import json
from pathlib import Path
import time

from .bounds import score_bounds, shortest_costs

CACHE = Path(__file__).resolve().parents[2] / "results/ilp_bound_cache.json"


def _key(board, starts, steps):
    blob = json.dumps([board.cells, sorted((s["pos"], s["stocks"]) for s in board.spots), starts, steps])
    return hashlib.sha1(blob.encode()).hexdigest()


def day_bound(board, starts, steps, seconds=30.0, workers=4, free_start=False, hint=None, brands=False):
    """Cận trên số suất một ngày cho các xe tuần tra xuất phát ở starts (bỏ qua nếu free_start).

    brands=True: thêm ràng buộc mọi loại đều được ít nhất một xe ghé (giữ D tối đa của ngày). Khi D phải tối đa,
    đây là cận đúng; không có ràng buộc này cận cho phép mọi xe dồn vào cụm nhiều điểm và bỏ loại ở xa.
    Không khả thi (không phủ nổi mọi loại) thì trả (-1, None, False).
    """
    from ortools.sat.python import cp_model

    spots = [s["pos"] for s in board.spots]
    stocks = [s["stocks"] for s in board.spots]
    n, cars = len(spots), len(starts)
    rows = [shortest_costs(board, pos) for pos in spots]
    far = 10 ** 9
    dist = [[rows[i].get(spots[j], far) for j in range(n)] for i in range(n)]
    begin = [[0] * n for _ in starts] if free_start else [
        [shortest_costs(board, start).get(spots[j], far) for j in range(n)] for start in starts]
    model = cp_model.CpModel()
    visit = [[None] * n for _ in range(cars)]
    for k in range(cars):
        arcs, terms = [], []
        depot = n
        idle = model.NewBoolVar(f"idle{k}")
        arcs.append((depot, depot, idle))
        for i in range(n):
            skip = model.NewBoolVar(f"skip{k}_{i}")
            arcs.append((i, i, skip))
            visit[k][i] = skip.Not()
            if begin[k][i] <= steps:
                lit = model.NewBoolVar(f"s{k}_{i}")
                arcs.append((depot, i, lit))
                if begin[k][i]:
                    terms.append((begin[k][i], lit))
            else:
                model.Add(skip == 1)
                continue
            lit = model.NewBoolVar(f"e{k}_{i}")
            arcs.append((i, depot, lit))
            for j in range(n):
                if i != j and dist[i][j] <= steps and begin[k][j] <= steps:
                    lit = model.NewBoolVar(f"x{k}_{i}_{j}")
                    arcs.append((i, j, lit))
                    terms.append((dist[i][j], lit))
        model.AddCircuit(arcs)
        model.Add(sum(c * l for c, l in terms) <= steps)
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
    if free_start:
        sizes = [sum(visit[k]) for k in range(cars)]
        for k in range(cars - 1):
            model.Add(sizes[k] >= sizes[k + 1])
    model.Maximize(sum(gains))
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = seconds
    solver.parameters.num_workers = workers
    solver.parameters.linearization_level = 2
    status = solver.Solve(model)
    if status == cp_model.INFEASIBLE:
        return -1, None, False
    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        # Không có lời giải nào trong hạn: BestObjectiveBound vẫn là cận hợp lệ của bài nới lỏng.
        return int(solver.BestObjectiveBound() + 1e-6), None, False
    return int(solver.BestObjectiveBound() + 1e-6), int(solver.ObjectiveValue()), status == cp_model.OPTIMAL


def _single(board, start, steps, seconds, workers, cache):
    """Cận số điểm một xe ghé được trong ngày (start=None: xuất phát tự do); có đệm theo khóa."""
    key = _key(board, [start], steps)
    entry = cache.get(key)
    if entry is None or (not entry["optimal"] and entry["seconds"] < seconds):
        started = time.time()
        bound, found, optimal = day_bound(board, [start], steps, seconds, workers, start is None)
        entry = {"bound": min(bound, cache[key]["bound"]) if key in cache else bound, "found": found,
                 "optimal": optimal, "seconds": seconds, "took": round(time.time() - started, 1)}
        cache[key] = entry
        CACHE.parent.mkdir(parents=True, exist_ok=True)
        CACHE.write_text(json.dumps(cache, indent=1), encoding="utf-8")
    return entry


def match_bound(board, kinds, seconds=30.0, workers=4, log=None, bounds=None):
    """Trần (U, D, Q) chặt hơn trần route của bounds.score_bounds.

    Mỗi ngày: Q_ngày <= min(kho ngày, Σ_xe số điểm xe ghé được). Trần route cũ dùng cận ng-route/MST
    cho số điểm mỗi xe; ở đây lấy thêm cận orienteering một xe giải bằng CP-SAT (tách theo xe là nới
    lỏng hợp lệ: bỏ ràng buộc chia chung kho, kho vẫn được giới hạn bởi tổng kho ngày) và lấy min
    theo từng xe từng ngày. Q toàn trận = min(Q route cũ, Σ ngày).
    """
    cache = json.loads(CACHE.read_text(encoding="utf-8")) if CACHE.exists() else {}
    bounds = bounds or score_bounds(board, kinds, tight=True)
    route = bounds["route"]
    patrols = [start for start, kind in zip(board.starts, kinds) if kind == 0]
    daily, total = [], 0
    for day, (steps, info) in enumerate(zip(board.day_steps, bounds["daily"])):
        visits = []
        for car, start in enumerate(patrols):
            entry = _single(board, start if day == 0 else None, steps, seconds, workers, cache)
            visits.append(min(entry["bound"], info["max_visits"][car]))
        old = min(info["portions"], sum(info["max_visits"]))
        new = min(info["portions"], sum(visits))
        daily.append({"day": day + 1, "steps": steps, "old": old, "new": new, "visits": visits})
        total += new
        if log:
            log(f"  ngày {day + 1} ({steps} step): cận cũ {old}, cận mới {new}, số điểm/xe {visits}")
    return (route[0], route[1], min(route[2], total)), daily
