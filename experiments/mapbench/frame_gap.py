"""Vì sao khung cặp ngày ngắn (pair_study) không thành bài thật: vị trí đầu, trạng thái đường, xăng.

python -X utf8 experiments/mapbench/frame_gap.py <thư mục lượt day> <map.json> <file khung>

Với ngày a và b của khung (đọc từ dòng `days a b`, 0-based), dùng trạng thái thật đầu ngày (state_XX.txt):
- mỗi xe tuần tra (ghép xe-lộ trình tối ưu theo max rồi tổng) cần bao nhiêu bước để tới điểm đầu lộ trình,
  và lộ trình dài bao nhiêu bước/xăng khi đường thông và khi dùng trạng thái đường thật;
- trong các ô đường RA/RB của khung, bao nhiêu ô đang đông/tắc;
- tổng xăng hai ngày của từng lộ trình khung (ngày b nối tiếp điểm cuối ngày a) so với dung tích bình.
Đường đi: Dijkstra theo (bước, xăng), chi phí rời ô như simulator (Board.cost).
"""
import heapq
import itertools
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from hexudon.model import Board  # noqa: E402


def main():
    run, map_path, frame_path = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
    cfg = json.loads(map_path.read_text(encoding="utf-8-sig"))
    board = Board.from_dict(cfg)
    spots = [s["pos"] for s in cfg["spots"]]
    lines = frame_path.read_text().splitlines()
    day_a, day_b = map(int, lines[0].split()[1:3])

    def routes(tag):
        i = next(k for k, l in enumerate(lines) if l.split()[:1] == [tag])
        n = int(lines[i].split()[1])
        return [list(map(int, l.split()))[1:] for l in lines[i + 1:i + 1 + n]]

    def roads(tag):
        return set(map(int, next(l for l in lines if l.startswith(tag + " ")).split()[2:]))

    A, B = routes("A"), routes("B")
    cache = {}

    def dij(src, traffic, key):
        if (src, key) in cache:
            return cache[src, key]
        dist, pq = {src: (0, 0)}, [(0, 0, src)]
        while pq:
            d, f, u = heapq.heappop(pq)
            if dist[u] != (d, f):
                continue
            dur, fuel = board.cost(u, traffic)
            for _, v in board.neighbors(u):
                nd = (d + dur, f + fuel)
                if v not in dist or nd < dist[v]:
                    dist[v] = nd
                    heapq.heappush(pq, (nd[0], nd[1], v))
        cache[src, key] = dist
        return dist

    def walk(start, seq, traffic, key):
        steps = fuel = 0
        for s in seq:
            d = dij(start, traffic, key)[spots[s]]
            steps, fuel, start = steps + d[0], fuel + d[1], spots[s]
        return steps, fuel

    def state(day):
        path = run / f"state_{day + 1:02d}.txt"
        if not path.exists():
            return None
        text = path.read_text().splitlines()
        kinds = list(map(int, text[1].split()[1:]))
        agents = [tuple(map(int, l.split()[1:])) for l in text if l.startswith("agent")]
        i = next(k for k, l in enumerate(text) if l.startswith("traffic"))
        n = int(text[i].split()[1])
        traffic = {int(l.split()[0]): int(l.split()[1]) for l in text[i + 1:i + 1 + n]}
        return kinds, agents, traffic

    for day, part, tag, starts in ((day_a, A, "RA", [r[0] for r in A]), (day_b, B, "RB", None)):
        st = state(day)
        if st is None:
            print(f"== ngày {day + 1}: thiếu state")
            continue
        kinds, agents, traffic = st
        patrol = [a for a, k in zip(agents, kinds) if k == 0]
        supply = [a[0] for a, k in zip(agents, kinds) if k == 1]
        R = roads(tag)
        level = [0, 0, 0]
        for c in R:
            level[traffic.get(c, 0)] += 1
        steps = board.day_steps[day]
        print(f"== ngày {day + 1} (S={steps}): {tag} {len(R)} ô: thông {level[0]} đông {level[1]} tắc {level[2]}; "
              f"xe tiếp tế ở {supply}")
        # ngày b: lộ trình nối tiếp điểm cuối ngày a; ngày a: bắt đầu ở spot đầu
        heads = starts if starts else [A[k][-1] for k in range(len(B))]
        tails = [r[1:] for r in part] if starts else part
        best = None
        for perm in itertools.permutations(range(len(part))):
            c = [dij(patrol[p][0], {}, "clear")[spots[heads[perm[p]]]][0] for p in range(len(part))]
            key = (max(c), sum(c))
            if best is None or key < best[0]:
                best = (key, perm, c)
        _, perm, reach = best
        for p in range(len(part)):
            k = perm[p]
            clear = walk(spots[heads[k]], tails[k], {}, "clear")
            real = walk(spots[heads[k]], tails[k], traffic, f"day{day}")
            print(f"  xe {p} @{patrol[p][0]} xăng {patrol[p][1]:3d} -> lộ trình {k} ({len(part[k])} spot): tới điểm đầu "
                  f"{reach[p]} bước; lộ trình thông {clear[0]} bước/{clear[1]} xăng, đường thật {real[0]} bước/{real[1]} "
                  f"xăng; tổng (thông) {reach[p] + clear[0]}/{steps}")
    print(f"== xăng hai ngày của khung (đường thông), bình {cfg['fuelLimits']}")
    for k in range(len(A)):
        ta, fa = walk(spots[A[k][0]], A[k][1:], {}, "clear")
        tb, fb = walk(spots[A[k][-1]], B[k], {}, "clear")
        print(f"  lộ trình {k}: ngày a {ta} bước/{fa} xăng, ngày b {tb} bước/{fb} xăng, tổng {fa + fb}")


if __name__ == "__main__":
    main()
