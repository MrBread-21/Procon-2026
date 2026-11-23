"""Bench chuẩn "% trần" trên 17 map BTC (9 Practice Qxx + 8 Mock M_Qxx), chạy offline.

% trần = Q đạt được / Q của cận chặt score_bounds(tight=True)["route"] của đúng đội hình đã chạy.
Điều kiện mặt đường: map Practice (players=1) dùng ngưỡng gốc nên xe nhà tự gây tắc; map Mock
(players=46) nhân ngưỡng với players để khớp máy chủ khi chỉ đội mình chơi (đường gần như luôn thông).
--roads clear ép mọi map về đường luôn thông (đo trần thực tế của planner khi không tắc).

Mỗi lượt: một tiến trình, tour `--seconds` giây/ngày (mode plain) hoặc chọn theo điểm hai ngày
(mode rollout = practice_best.simulate_rollout). Biến thể: --params '{"khóa": giá trị}' ghi đè
tour.PARAMS trong tiến trình con.

python -X utf8 experiments/bench90.py --seconds 2 --workers 4
python -X utf8 experiments/bench90.py Q03 Q08 --seeds 0 1 --params '{"noise": 1.0}' --tag noise1
"""

import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
import json
import os
from pathlib import Path
import statistics
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from hexudon import tour
from hexudon.bounds import score_bounds
from hexudon.model import Board, State
from hexudon.planner import plan_day
from hexudon.simulator import simulate_day

MAPS = ROOT / "experiments/data/maps"
OUT = ROOT / "results/bench90"
BOUNDS_FILE = OUT / "bounds.json"


def load(name, roads):
    config = json.loads((MAPS / f"{name}.json").read_text(encoding="utf-8"))
    players = config.get("players") or 1
    if roads == "clear":
        config["busyThreshold"], config["jammedThreshold"] = 10 ** 6, 10 ** 6
    elif players > 1:
        config["busyThreshold"] *= players
        config["jammedThreshold"] *= players
    return config


def layouts(count):
    return [[int(i == s) for i in range(count)] for s in range(count)]


def bounds_for(names):
    """Cận route chặt cho mọi đội hình một xe tiếp tế; lưu đệm vào results/bench90/bounds.json."""
    cached = json.loads(BOUNDS_FILE.read_text(encoding="utf-8")) if BOUNDS_FILE.exists() else {}
    changed = False
    for name in names:
        if name in cached:
            continue
        board = Board.from_dict(load(name, "real"))
        cache = {}
        cached[name] = {"".join(map(str, kinds)): list(score_bounds(board, kinds, cache, tight=True)["route"])
                        for kinds in layouts(len(board.starts))}
        changed = True
        print(f"cận {name}: {cached[name]}", flush=True)
    if changed:
        OUT.mkdir(parents=True, exist_ok=True)
        BOUNDS_FILE.write_text(json.dumps(cached, indent=1), encoding="utf-8")
    return cached


ILP_FILE = OUT / "ilp_bounds.json"


def ilp_bounds_for(names, bounds, seconds=30.0, workers=3):
    """Trần CP-SAT (ilp_bound.match_bound) cho đội hình có cận route cao nhất của mỗi map."""
    from hexudon.ilp_bound import match_bound
    cached = json.loads(ILP_FILE.read_text(encoding="utf-8")) if ILP_FILE.exists() else {}
    for name in names:
        table = bounds[name]
        key = max(table, key=lambda k: table[k][2])
        if name in cached and key in cached[name]:
            continue
        board = Board.from_dict(load(name, "real"))
        bound, daily = match_bound(board, [int(c) for c in key], seconds, workers)
        cached.setdefault(name, {})[key] = {"bound": list(bound), "daily": daily}
        print(f"trần CP-SAT {name} {key}: {bound} (route {table[key]})", flush=True)
        OUT.mkdir(parents=True, exist_ok=True)
        ILP_FILE.write_text(json.dumps(cached, indent=1), encoding="utf-8")
    return cached


def run(name, kinds, seed, seconds, mode, look, roads, params):
    tour.PARAMS.update(params)
    config = load(name, roads)
    started = time.time()
    if mode == "rollout":
        from hexudon.practice_best import simulate_rollout
        result = simulate_rollout(config, kinds, seconds, look, seed)
        score = tuple(result["score"]) if result else None
        days = result["days"] if result else None
    else:
        board = Board.from_dict(config)
        state = State.initial(board, kinds)
        days, daily = [], []
        for steps in board.day_steps:
            plan = plan_day(board, state, steps, "tour", seconds, seed=seed)
            checked = simulate_day(board, state, plan.actions, steps)
            if not checked.valid:
                return name, kinds, seed, None, time.time() - started, None
            days.append(plan.actions)
            daily.append(checked.state.portions - state.portions)
            state = checked.state
        score = state.score()
        days = {"actions": days, "daily": daily}
    return name, kinds, seed, score, time.time() - started, days


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("maps", nargs="*", help="Tên map (mặc định cả 17)")
    parser.add_argument("--seconds", type=float, default=2.0)
    parser.add_argument("--seeds", type=int, nargs="+", default=[0])
    parser.add_argument("--layout", choices=["best", "all"], default="best",
                        help="best = đội hình 1 xe tiếp tế có cận cao nhất; all = mọi vị trí xe tiếp tế")
    parser.add_argument("--mode", choices=["plain", "rollout"], default="plain")
    parser.add_argument("--look", type=float, default=1.0, help="Giây nhìn trước ở mode rollout")
    parser.add_argument("--roads", choices=["real", "clear"], default="real")
    parser.add_argument("--params", default="{}", help="JSON ghi đè tour.PARAMS")
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--tag", default="base")
    parser.add_argument("--save-days", action="store_true", help="Lưu chuỗi lệnh lượt tốt nhất mỗi map")
    args = parser.parse_args()
    names = args.maps or sorted(p.stem for p in MAPS.glob("*.json"))
    bounds = bounds_for(names)
    params = json.loads(args.params)
    jobs = []
    for name in names:
        table = bounds[name]
        keys = sorted(table, key=lambda k: table[k][2], reverse=True)
        chosen = keys[:1] if args.layout == "best" else keys
        jobs += [(name, [int(c) for c in key], seed) for key in chosen for seed in args.seeds]
    rows, best_days = [], {}
    started = time.time()
    with ProcessPoolExecutor(args.workers) as pool:
        futures = [pool.submit(run, name, kinds, seed, args.seconds, args.mode, args.look, args.roads, params)
                   for name, kinds, seed in jobs]
        for future in as_completed(futures):
            name, kinds, seed, score, took, days = future.result()
            bound = bounds[name]["".join(map(str, kinds))]
            pct = 100 * score[2] / bound[2] if score else 0.0
            full_d = bool(score) and score[0] == bound[0] and score[1] == bound[1]
            rows.append({"map": name, "kinds": kinds, "seed": seed, "score": score, "bound": bound,
                         "daily": days.get("daily") if isinstance(days, dict) else None,
                         "pct": round(pct, 2), "full_ud": full_d, "seconds": round(took, 1)})
            if score and (name not in best_days or tuple(score) > tuple(best_days[name][0])):
                best_days[name] = (score, kinds, seed, days)
            print(f"{name:6} {''.join(map(str, kinds))} s{seed}: {score} / {tuple(bound)} = {pct:5.1f}%"
                  f"{'' if full_d else '  (thiếu U/D!)'}  {took:.0f}s", flush=True)
    per_map = {}
    for row in rows:
        per_map.setdefault(row["map"], []).append(row)
    print(f"\n== {args.tag}: mode {args.mode}, {args.seconds}s/ngày, roads {args.roads}, params {params}")
    summary = {}
    ilp = json.loads(ILP_FILE.read_text(encoding="utf-8")) if ILP_FILE.exists() else {}
    for name in names:
        group = per_map.get(name, [])
        best = max(group, key=lambda r: tuple(r["score"] or (0, 0, 0)))
        mean = statistics.mean(r["pct"] for r in group)
        summary[name] = {"best_pct": best["pct"], "mean_pct": round(mean, 2), "best": best["score"],
                         "kinds": best["kinds"], "bound": best["bound"],
                         "missing_ud": sum(not r["full_ud"] for r in group), "runs": len(group)}
        tight = ilp.get(name, {}).get("".join(map(str, best["kinds"])))
        extra = ""
        if tight:
            q = tight["bound"][2]
            summary[name]["ilp_bound"] = q
            summary[name]["ilp_mean_pct"] = round(statistics.mean(
                100 * (r["score"] or (0, 0, 0))[2] / q for r in group), 2)
            extra = f"  | trần CP-SAT {q}: TB {summary[name]['ilp_mean_pct']:5.1f}%"
        print(f"{name:6} TB {mean:5.1f}%  tốt nhất {best['pct']:5.1f}% {best['score']} cận {tuple(best['bound'])}"
              f"  thiếu U/D {summary[name]['missing_ud']}/{len(group)}{extra}")
    groups = {"Practice": [n for n in names if not n.startswith("M_")], "Mock": [n for n in names if n.startswith("M_")]}
    for label, members in groups.items():
        if members:
            mean = statistics.mean(summary[n]["mean_pct"] for n in members)
            pooled = 100 * sum(summary[n]["best"][2] for n in members) / sum(summary[n]["bound"][2] for n in members)
            line = f"{label}: TB % trần {mean:.2f}; tổng Q tốt nhất / tổng cận {pooled:.2f}%"
            if all("ilp_mean_pct" in summary[n] for n in members):
                line += f"; TB % trần CP-SAT {statistics.mean(summary[n]['ilp_mean_pct'] for n in members):.2f}"
            print(line)
    print(f"Tổng thời gian {time.time() - started:.0f}s")
    OUT.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d_%H%M%S")
    out = OUT / f"{stamp}_{args.tag}.json"
    out.write_text(json.dumps({"args": vars(args), "summary": summary, "rows": rows}, indent=1), encoding="utf-8")
    if args.save_days:
        (OUT / f"{stamp}_{args.tag}_days.json").write_text(json.dumps(
            {n: {"score": s, "kinds": k, "seed": sd, "days": d} for n, (s, k, sd, d) in best_days.items()}),
            encoding="utf-8")
    print(f"Đã lưu {out}")


if __name__ == "__main__":
    main()
