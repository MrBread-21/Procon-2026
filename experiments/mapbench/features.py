"""Đặc trưng độ khó về D của từng map trong bộ đo (để thiết kế bộ tự chọn cấu hình khó/dễ).

python -X utf8 experiments/mapbench/features.py  -> experiments/mapbench/results/features.json

cover_smooth / cover_busy: cận dưới thô số bước để P xe tuần tra phủ mọi loại (mỗi loại chọn một điểm,
loại trùng lấy điểm theo SA), đường thông (1 bước) hoặc đường đông (2 bước). So với ngày ngắn nhất:
  short_smooth = min(daySteps) / cover_smooth  (< 1: ngày ngắn nhất không thể đủ D kể cả đường thông)
  short_busy   = min(daySteps) / cover_busy    (< 1: cần giữ đường thông cho ngày ngắn -> cấu hình khó)
fuel_days = 2 * fuel / trung vị daySteps (số ngày một bình đi được trên đồng bằng).
"""

from concurrent.futures import ProcessPoolExecutor
import heapq
import json
import math
from pathlib import Path
import random
import statistics

ROOT = Path(__file__).resolve().parents[2]
BENCH = ROOT / "experiments/mapbench"
DY = [-1, -1, 0, 1, 1, 0]
DXE = [0, 1, 1, 1, 0, -1]
DXO = [-1, 0, 1, 0, -1, -1]


def distances(cfg, road_cost):
    h, w = cfg["map"]["height"], cfg["map"]["width"]
    cells = [c for row in cfg["map"]["cells"] for c in row]

    def cost(p):
        c = cells[p]
        return 2 if c == 0 else 3 if c == 2 else road_cost

    def neighbors(p):
        y, x = divmod(p, w)
        for d in range(6):
            ny, nx = y + DY[d], x + (DXE[d] if y % 2 == 0 else DXO[d])
            if 0 <= ny < h and 0 <= nx < w and cells[ny * w + nx] != 3:
                yield ny * w + nx

    spots = [s["pos"] for s in cfg["spots"]]
    table = []
    for src in spots:
        dist = {src: 0}
        heap = [(0, src)]
        while heap:
            d, u = heapq.heappop(heap)
            if d > dist[u]:
                continue
            for v in neighbors(u):
                nd = d + cost(u)
                if nd < dist.get(v, 1 << 30):
                    dist[v] = nd
                    heapq.heappush(heap, (nd, v))
        table.append([dist.get(p, 9999) for p in spots])
    return table


def minmax_cover(cfg, road_cost, paths, iters=40000, seed=1):
    """SA: chọn một điểm mỗi loại, chia thành `paths` đường đi, tối thiểu đường dài nhất."""
    dist = distances(cfg, road_cost)
    by_brand = {}
    for i, s in enumerate(cfg["spots"]):
        by_brand.setdefault(s["brand"], []).append(i)
    brands = list(by_brand)
    rng = random.Random(seed)
    pick = {b: rng.choice(v) for b, v in by_brand.items()}
    order = brands[:]
    rng.shuffle(order)
    n = len(order)
    paths = max(1, min(paths, n))
    cuts = sorted(rng.sample(range(1, n), paths - 1)) if paths > 1 else []

    def value(order, cuts, pick):
        segs, b = [], 0
        for c in cuts + [n]:
            seg = [pick[x] for x in order[b:c]]
            segs.append(sum(dist[seg[i]][seg[i + 1]] for i in range(len(seg) - 1)))
            b = c
        return max(segs) * 1000 + sum(segs)

    cur = value(order, cuts, pick)
    best = cur
    for it in range(iters):
        temp = 20.0 * (0.01 / 20.0) ** (it / iters)
        o, c, p = order, cuts, pick
        r = rng.random()
        if r < 0.45:
            i, j = sorted(rng.sample(range(n), 2))
            o = order[:i] + order[i:j + 1][::-1] + order[j + 1:]
        elif r < 0.75:
            o = order[:]
            v = o.pop(rng.randrange(n))
            o.insert(rng.randrange(n), v)
        elif r < 0.9 and paths > 1:
            c = cuts[:]
            k = rng.randrange(paths - 1)
            c[k] += rng.choice([-1, 1])
            if not 0 < c[k] < n or len(set(c)) < paths - 1:
                continue
            c.sort()
        else:
            b = rng.choice(brands)
            if len(by_brand[b]) == 1:
                continue
            p = dict(pick)
            p[b] = rng.choice(by_brand[b])
        nv = value(o, c, p)
        if nv <= cur or rng.random() < math.exp((cur - nv) / (temp * 1000)):
            order, cuts, pick, cur = o, c, p, nv
            best = min(best, cur)
    return best // 1000


def features(path):
    cfg = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    patrols = len(cfg["agents"]) - 1
    steps = cfg["daySteps"]
    # Nhiều lần khởi động, nhiều vòng: SA thô dễ kẹt (Q1 trận 28: 40k vòng cho 65, đội 62 tìm được 53–55).
    smooth = min(minmax_cover(cfg, 1, patrols, iters=200000, seed=s) for s in range(4))
    busy = min(minmax_cover(cfg, 2, patrols, iters=200000, seed=s) for s in range(4))
    brands = len({s["brand"] for s in cfg["spots"]})
    return {"map": Path(path).stem, "agents": len(cfg["agents"]), "spots": len(cfg["spots"]), "brands": brands,
            "dup_ratio": round(len(cfg["spots"]) / brands, 2), "players": cfg.get("players", 1),
            "busy": cfg["busyThreshold"], "jam": cfg["jammedThreshold"], "fuel": cfg["fuelLimits"],
            "min_steps": min(steps), "median_steps": statistics.median(steps),
            "short_days": sum(s < 0.85 * statistics.mean(steps) for s in steps),
            "cover_smooth": smooth, "cover_busy": busy,
            "short_smooth": round(min(steps) / max(1, smooth), 2), "short_busy": round(min(steps) / max(1, busy), 2),
            "fuel_days": round(2 * cfg["fuelLimits"] / statistics.median(steps), 2)}


def main():
    paths = sorted((BENCH / "maps").glob("*.json"))
    with ProcessPoolExecutor(1) as pool:
        rows = list(pool.map(features, paths))
    out = BENCH / "results/features.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(rows, indent=1), encoding="utf-8")
    for r in rows:
        print(f"{r['map']:24} short_smooth {r['short_smooth']:5} short_busy {r['short_busy']:5} "
              f"fuel_days {r['fuel_days']:5} thr {r['busy']}/{r['jam']} dup {r['dup_ratio']} players {r['players']}")


if __name__ == "__main__":
    main()
