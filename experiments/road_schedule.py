"""Thử "lịch dùng đường" nhiều ngày trên map Practice (xe nhà tự gây tắc).

Mỗi lịch là chuỗi chữ số, một chữ số mỗi ngày = chỉ số mức phạt đường trong LEVELS truyền cho
tour.plan_tour(road_weights=...). Mức 0 = không phạt; mức cao = tránh đường để cửa sổ 2 ngày sạch
cho ngày sau. Chỉ gọi plan_tour, không sửa tour.py. In Q từng ngày và tổng.

python -X utf8 experiments/road_schedule.py Q01 0000000000 3333300000 --seconds 2
"""

import argparse
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "experiments"))
from bench90 import bounds_for, load
from hexudon.model import Board, State
from hexudon.simulator import simulate_day
from hexudon.tour import plan_tour

# (ô còn thông, ô sẽ đông, ô sẽ tắc) tính bằng step thêm vào trọng số Dijkstra.
LEVELS = [(0, 0, 0), (0.2, 1, 3), (0.5, 2, 6), (1.5, 3, 8), (3, 6, 12), (0, 2, 6), (0, 4, 10)]


def run(name, kinds, schedule, seconds, seed):
    board = Board.from_dict(load(name, "real"))
    state = State.initial(board, kinds)
    daily = []
    for day, steps in enumerate(board.day_steps):
        weights = LEVELS[int(schedule[day])]
        actions = plan_tour(board, state, steps, seconds, 1.0, seed, weights if any(weights) else None)
        checked = simulate_day(board, state, actions, steps)
        if not checked.valid:
            return schedule, None, daily
        before = state.portions
        state = checked.state
        busy = sum(1 for s in state.traffic.values() if s == 1)
        jam = sum(1 for s in state.traffic.values() if s == 2)
        daily.append((state.portions - before, busy, jam))
    return schedule, state.score(), daily


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("map")
    parser.add_argument("schedules", nargs="+")
    parser.add_argument("--seconds", type=float, default=2.0)
    parser.add_argument("--seeds", type=int, nargs="+", default=[0])
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    table = bounds_for([args.map])[args.map]
    key = max(table, key=lambda k: table[k][2])
    kinds = [int(c) for c in key]
    with ProcessPoolExecutor(args.workers) as pool:
        futures = [pool.submit(run, args.map, kinds, s, args.seconds, seed)
                   for s in args.schedules for seed in args.seeds]
        for future in futures:
            schedule, score, daily = future.result()
            print(f"{args.map} {schedule}: {score}  Q/ngày {[d[0] for d in daily]}  "
                  f"đông/tắc {[f'{d[1]}/{d[2]}' for d in daily]}", flush=True)


if __name__ == "__main__":
    main()
