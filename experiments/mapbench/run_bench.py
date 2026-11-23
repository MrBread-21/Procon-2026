"""Chạy solver C++ (và tuỳ chọn planner Python) trên bộ map kiểm thử, chấm lại bằng simulator Python.

python -X utf8 experiments/mapbench/run_bench.py --bin cpp/hexudon.exe --day-ms 2000 --threads 4 --tag base
Kết quả: experiments/mapbench/results/<tag>.json (mỗi map: đội hình, điểm từng cấu hình, D từng ngày, lỗi).

Cấu hình C++ (đều beam cuốn chiếu --rbeam 3 --rcands 4 --rdepth 2 --rkeep 2):
  hard  --reserve 1 (đặt trước đường, horizon 2)
  easy  --horizon 1
Map players > 1: C++ tự nhân ngưỡng với players; simulator Python nhận ngưỡng đã nhân (players = 1),
tức giả định các đội khác không làm tắc đường (giống bench90).
"""

import argparse
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from hexudon.model import Board, State  # noqa: E402
from hexudon.simulator import simulate_day  # noqa: E402

BENCH = ROOT / "experiments/mapbench"
RECIPES = {
    "hard": ["--reserve", "1"],
    "easy": ["--horizon", "1"],
}
BEAM = ["--rbeam", "3", "--rcands", "4", "--rdepth", "2", "--rkeep", "2"]


def to_text(cfg):
    m = cfg["map"]
    out = [f"{m['height']} {m['width']}"]
    out += [" ".join(map(str, row)) for row in m["cells"]]
    out.append(str(len(cfg["spots"])))
    out += [f"{s['pos']} {s['brand']} {s['stocks']}" for s in cfg["spots"]]
    out.append(str(len(cfg["agents"])))
    out.append(" ".join(map(str, cfg["agents"])))
    out.append(str(cfg["fuelLimits"]))
    out.append(str(len(cfg["daySteps"])))
    out.append(" ".join(map(str, cfg["daySteps"])))
    out.append(f"{cfg.get('players', 1)} {cfg['busyThreshold']} {cfg['jammedThreshold']}")
    secs = cfg.get("daySeconds") or [30] * len(cfg["daySteps"])
    out.append(" ".join(str(int(x)) for x in secs))
    out.append(str(int(cfg.get("agent_selection_time_limit", 30))))
    return "\n".join(out) + "\n"


def py_board(cfg):
    """Board cho simulator Python; players > 1 thì nhân ngưỡng (đội khác coi như không đi đường)."""
    players = cfg.get("players", 1) or 1
    scaled = dict(cfg, busyThreshold=cfg["busyThreshold"] * players, jammedThreshold=cfg["jammedThreshold"] * players)
    return Board.from_dict(scaled)


def load_plan(path):
    kinds, days = None, []
    for line in open(path, encoding="utf-8"):
        line = line.strip()
        if not line:
            continue
        if line.startswith("kinds"):
            kinds = [int(x) for x in line.split()[1:]]
        elif line.startswith("score"):
            continue
        elif line.startswith("day"):
            days.append([])
        else:
            days[-1].append([int(x) for x in line.split()])
    return kinds, days


def replay(board, kinds, days):
    state = State.initial(board, kinds)
    daily = []
    for d, actions in enumerate(days):
        actions = actions + [[] for _ in range(len(kinds) - len(actions))]
        r = simulate_day(board, state, actions, board.day_steps[d])
        if not r.valid:
            return None, daily, r.errors[:2]
        daily.append(r.state.daily_sum - state.daily_sum)
        state = r.state
    return list(state.score()), daily, None


def run(cmd, timeout):
    started = time.time()
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return proc.returncode, proc.stdout, proc.stderr, time.time() - started
    except subprocess.TimeoutExpired:
        return "timeout", "", "", time.time() - started


def pick_kinds(binary, problem, threads, timeout):
    code, out, err, secs = run([binary, "kinds", problem, "--day-ms", "300", "--threads", str(threads),
                                "--maxref", "2", "--reps", "1"], timeout)
    for line in out.splitlines():
        parts = line.split()
        if len(parts) >= 3 and parts[0] == "1" and set(parts[1]) <= {"0", "1"}:
            return [int(c) for c in parts[1]], secs, None
    return None, secs, f"kinds lỗi (mã {code}): {(err or out)[-200:]}"


def bench_map(path, args):
    try:
        return _bench_map(path, args)
    except Exception as error:  # một map lỗi không được làm dừng cả bộ đo
        return {"map": Path(path).stem, "family": "?", "d_ref": 0, "runs": {},
                "error": f"{type(error).__name__}: {error}"}


def _bench_map(path, args):
    cfg = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    name = Path(path).stem
    work = BENCH / "work" / args.tag
    work.mkdir(parents=True, exist_ok=True)
    problem = work / f"{name}.txt"
    problem.write_text(to_text(cfg), encoding="utf-8")
    board = py_board(cfg)
    brands = len({s["brand"] for s in cfg["spots"]})
    row = {"map": name, "family": cfg.get("bench", {}).get("family", "real"), "brands": brands,
           "days": len(cfg["daySteps"]), "d_ref": brands * len(cfg["daySteps"]),
           "thr": [cfg["busyThreshold"], cfg["jammedThreshold"]], "players": cfg.get("players", 1),
           "fuel": cfg["fuelLimits"], "agents": len(cfg["agents"]), "runs": {}}
    kinds, secs, error = pick_kinds(args.bin, str(problem), args.threads, 600)
    row["kinds_secs"] = round(secs, 1)
    if kinds is None:
        row["error"] = error
        return row
    row["kinds"] = kinds
    per_day = args.day_ms / 1000
    for recipe, extra in RECIPES.items():
        plan = work / f"{name}_{recipe}.txt"
        if plan.exists():
            plan.unlink()
        cmd = [args.bin, "solve", str(problem), str(plan), "--kinds", ",".join(map(str, kinds)),
               "--threads", str(args.threads), "--day-ms", str(args.day_ms), "--seed", str(args.seed)] + BEAM + extra
        code, out, err, secs = run(cmd, timeout=len(cfg["daySteps"]) * per_day * 3 + 120)
        entry = {"secs": round(secs, 1), "code": code}
        if plan.exists():
            score, daily, errors = replay(board, *load_plan(plan))
            entry.update(score=score, daily=daily, invalid=errors)
        else:
            entry["error"] = (err or out)[-300:]
        row["runs"][recipe] = entry
    return row


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--bin", default=str(ROOT / "cpp/hexudon.exe"))
    parser.add_argument("--maps", default=str(BENCH / "maps/*.json"))
    parser.add_argument("--day-ms", type=int, default=2000)
    parser.add_argument("--threads", type=int, default=4)
    parser.add_argument("--parallel", type=int, default=1, help="Số map chạy cùng lúc")
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--tag", default="base")
    args = parser.parse_args()
    args.bin = str(Path(args.bin).resolve())
    paths = sorted(Path().glob(args.maps)) if not Path(args.maps).is_absolute() else \
        sorted(Path(args.maps).parent.glob(Path(args.maps).name))
    out = BENCH / "results" / f"{args.tag}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    rows = []
    with ProcessPoolExecutor(args.parallel) as pool:
        for row in pool.map(bench_map, paths, [args] * len(paths)):
            rows.append(row)
            runs = " | ".join(f"{k} {v.get('score')} {v.get('secs')}s" + (f" LỖI {v.get('error', v.get('invalid'))}"[:80]
                              if v.get("error") or v.get("invalid") else "") for k, v in row["runs"].items())
            print(f"{row['map']:24} {row.get('kinds')} D_ref {row['d_ref']} | {runs}"
                  + (f" | {row['error'][:120]}" if row.get("error") else ""), flush=True)
            out.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
