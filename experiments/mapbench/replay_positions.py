"""Chạy solver của mình cho từng ngày, xuất phát đúng từ vị trí và xăng đầu ngày của một đội khác trên Mock.

python -X utf8 experiments/mapbench/replay_positions.py Q03 --team 78 [--threads 7] [--budget 6]
Dữ liệu: results/mock_rounds/harvest_days.jsonl (cells/fuel/kinds sau mỗi ngày; ngày 1 = vị trí xuất phát của đề).
So sánh Q ngày của mình (từ cùng vị trí) với Q ngày của đội đó: mình >= họ ở mọi ngày nghĩa là phần họ hơn nằm ở
vị trí cuối ngày (lập kế hoạch nhiều ngày), không phải ở lộ trình trong ngày. Đường coi như thông (Mock nhân ngưỡng
tắc với số đội); loại đã có lấy là mọi loại từ ngày 2 (gần đúng: chỉ ảnh hưởng thưởng loại mới).
"""

import argparse
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from hexudon.cpp_bridge import DEFAULT_FLAGS, auto_of, binary_for, prepare, state_text, write_problem  # noqa: E402
from hexudon.model import Agent, Board, State  # noqa: E402


def snapshots(question, team):
    """Lần chơi gần nhất của đội: {days_submitted: (cells, fuel, kinds)} và Q từng ngày."""
    path = ROOT / "results/mock_rounds/harvest_days.jsonl"
    runs, current = [], None
    for line in path.read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        info = row.get("teams", {}).get(team)
        if row.get("question") != question or not info or "cells" not in info:
            continue
        day = info["days_submitted"]
        if current is None or day < max(current):
            current = {}
            runs.append(current)
        current[day] = (info["cells"], info["fuel"], info["kinds"], info["servings"])
    return runs[-1] if runs else {}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("question")
    parser.add_argument("--team", default="78")
    parser.add_argument("--threads", type=int, default=7)
    parser.add_argument("--budget", type=float, default=6.0)
    parser.add_argument("--bin", default=str(ROOT / "cpp/hexudon.exe"))
    args = parser.parse_args()
    snap = snapshots(args.question, args.team)
    if not snap:
        sys.exit(f"Chưa có ảnh chụp cells của đội {args.team} ở {args.question}.")
    cfg = json.loads((ROOT / f"experiments/mapbench/maps/real_old_M_{args.question}.json").read_text(encoding="utf-8-sig"))
    players = cfg.get("players", 1) or 1
    board = Board.from_dict(dict(cfg, busyThreshold=cfg["busyThreshold"] * players,
                                 jammedThreshold=cfg["jammedThreshold"] * players))
    any_day = next(iter(snap.values()))
    kinds = [0 if k == "patrol" else 1 for k in any_day[2]]
    folder = ROOT / "experiments/mapbench/work" / f"replay_{args.question}_{args.team}"
    binary = binary_for(cfg, args.bin)
    problem = write_problem(cfg, folder)
    mode = prepare(cfg, kinds, folder, binary=binary, auto=auto_of(DEFAULT_FLAGS))
    every = {s["brand"] for s in cfg["spots"]}
    rows = []
    for d in range(1, len(cfg["daySteps"]) + 1):
        theirs = snap[d][3] - snap[d - 1][3] if d in snap and (d == 1 or d - 1 in snap) else None
        if d == 1:
            agents = [Agent(k, p, board.fuel_limit if k == 0 else 0) for k, p in zip(kinds, board.starts)]
        elif d - 1 in snap:
            cells, fuel, _, _ = snap[d - 1]
            agents = [Agent(k, c, (f if f is not None else 0) if k == 0 else 0) for k, c, f in zip(kinds, cells, fuel)]
        else:
            rows.append((d, None, theirs))
            continue
        state = State(agents, brands=set(every) if d > 1 else set(), day=d - 1)
        sp = folder / f"state_{d:02d}.txt"
        sp.write_text(state_text(state), encoding="utf-8")
        out = folder / f"out_{d:02d}.txt"
        cmd = [str(binary), "day", str(problem), str(sp), str(out), "--budget-ms", str(int(args.budget * 1000)),
               "--threads", str(args.threads), "--cache", str(folder / "cache.bin"), *DEFAULT_FLAGS]
        subprocess.run(cmd, capture_output=True, text=True, timeout=args.budget + 30)
        ours = None
        if out.exists():
            for line in out.read_text(encoding="utf-8").splitlines():
                if line.startswith("score "):
                    ours = int(line.split()[2])
        rows.append((d, ours, theirs))
        print(f"ngày {d}: mình từ vị trí của đội {args.team} = {ours}, đội {args.team} = {theirs}", flush=True)
    both = [(o, t) for _, o, t in rows if o is not None and t is not None]
    print(f"chế độ {mode}; tổng các ngày so được: mình {sum(o for o, _ in both)} / họ {sum(t for _, t in both)}")


if __name__ == "__main__":
    main()
