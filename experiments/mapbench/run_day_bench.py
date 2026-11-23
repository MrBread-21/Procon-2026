"""Bộ đo theo đúng đường đi của client thi: prep rồi gọi `hexudon day` từng ngày qua cpp_bridge.

python -X utf8 experiments/mapbench/run_day_bench.py --budget 2 --threads 4 --tag day_auto
Đội hình: lấy từ kết quả bench `solve` trước (--kinds-from, để so công bằng) hoặc `pick`.
Kết quả: experiments/mapbench/results/<tag>.json.
"""

import argparse
import json
from pathlib import Path
import shutil
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from hexudon.cpp_bridge import CppSession, pick_kinds, prepare  # noqa: E402
from hexudon.model import Board, State  # noqa: E402
from hexudon.simulator import simulate_day  # noqa: E402

BENCH = ROOT / "experiments/mapbench"


def play(cfg, kinds, budget, threads, folder, binary, flags):
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    prepare(cfg, kinds, folder, binary=binary)
    players = cfg.get("players", 1) or 1
    board = Board.from_dict(dict(cfg, busyThreshold=cfg["busyThreshold"] * players,
                                 jammedThreshold=cfg["jammedThreshold"] * players))
    state = State.initial(board, kinds)
    daily, times, failures = [], [], []
    for day, steps in enumerate(board.day_steps):
        started = time.time()
        session = CppSession(cfg, board, state, budget, folder, binary=binary, threads=threads, flags=flags)
        actions = session.result()
        times.append(round(time.time() - started, 2))
        if actions is None:
            failures.append((day + 1, session.process.returncode))
            actions = [[-steps] for _ in kinds]
        result = simulate_day(board, state, actions, steps)
        daily.append(result.state.daily_sum - state.daily_sum)
        state = result.state
    return {"score": list(state.score()), "daily": daily, "max_secs": max(times), "failures": failures}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--bin", default=str(ROOT / "cpp/hexudon.exe"))
    parser.add_argument("--maps", default="*.json")
    parser.add_argument("--budget", type=float, default=2.0)
    parser.add_argument("--threads", type=int, default=4)
    parser.add_argument("--flags", default="", help="Rỗng = cờ mặc định của cpp_bridge (--auto 1, beam)")
    parser.add_argument("--kinds-from", default=str(BENCH / "results/v0_2s.json"))
    parser.add_argument("--tag", default="day_auto")
    args = parser.parse_args()
    known = {}
    if args.kinds_from and Path(args.kinds_from).exists():
        known = {r["map"]: r.get("kinds") for r in json.loads(Path(args.kinds_from).read_text(encoding="utf-8"))}
    out = BENCH / "results" / f"{args.tag}.json"
    rows = []
    for path in sorted((BENCH / "maps").glob(args.maps)):
        cfg = json.loads(path.read_text(encoding="utf-8-sig"))
        name = path.stem
        folder = BENCH / "work" / args.tag / name
        kinds = known.get(name) or pick_kinds(cfg, 20, folder, binary=args.bin, threads=args.threads) \
            or [int(i == 0) for i in range(len(cfg["agents"]))]
        started = time.time()
        try:
            row = play(cfg, kinds, args.budget, args.threads, folder, args.bin, args.flags.split())
        except Exception as error:
            row = {"error": f"{type(error).__name__}: {error}"}
        row.update(map=name, kinds=kinds, secs=round(time.time() - started, 1),
                   d_ref=len({s["brand"] for s in cfg["spots"]}) * len(cfg["daySteps"]))
        rows.append(row)
        out.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"{name:24} {kinds} D_ref {row['d_ref']} | {row.get('score')} max {row.get('max_secs')}s/ngày "
              f"lỗi {row.get('failures', row.get('error'))}", flush=True)


if __name__ == "__main__":
    main()
