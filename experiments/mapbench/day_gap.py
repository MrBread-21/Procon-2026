"""Mỗi ngày: số suất thực so với trần CP-SAT (phủ đủ loại) từ đúng vị trí đầu ngày, cho mình và cho một đội Mock.

python -X utf8 experiments/mapbench/day_gap.py --map real_old_M_Q03 --ours experiments/mapbench/work/val_r0b_M/real_old_M_Q03 \
    --question Q03 --team 78 --data results/server_data/mock_days.jsonl [--seconds 20]

Trần (ilp_bound.day_bound, brands=True) bỏ qua xăng và giao thông nên là cận trên. Mình thấp hơn trần nhiều hơn đội kia ở
cùng ngày nghĩa là lộ trình trong ngày của mình kém; trần của mình thấp hơn trần của họ nghĩa là vị trí đầu ngày kém.
"""

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from hexudon.ilp_bound import day_bound  # noqa: E402
from hexudon.model import Board  # noqa: E402
from replay_positions import snapshots  # noqa: E402


def ours(folder, days):
    """[(vị trí xe tuần tra đầu ngày, suất thực trong ngày)] từ state_XX.txt và dòng score của cpp_XX.txt."""
    folder = Path(folder)
    out = []
    for d in range(1, days + 1):
        lines = (folder / f"state_{d:02d}.txt").read_text(encoding="utf-8").splitlines()
        kinds = [int(x) for x in lines[1].split()[1:]]
        pos = [int(l.split()[1]) for l in lines if l.startswith("agent")]
        score = next(l for l in (folder / f"cpp_{d:02d}.txt").read_text(encoding="utf-8").splitlines()
                     if l.startswith("score"))
        out.append(([p for p, k in zip(pos, kinds) if k == 0], int(score.split()[2])))
    return out


def theirs(cfg, question, team, data, starts_at):
    key, snap = snapshots(question, team, data, starts_at)
    out = []
    for d in range(1, len(cfg["daySteps"]) + 1):
        cells, _, kinds, servings = snap[d]
        start = cfg["agents"] if d == 1 else snap[d - 1][0]
        before = snap[d - 1][3] if d > 1 else 0
        out.append(([p for p, k in zip(start, kinds) if k == "patrol"], servings - before))
    return key, out


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--map", required=True)
    parser.add_argument("--ours", required=True)
    parser.add_argument("--question", required=True)
    parser.add_argument("--team", default="78")
    parser.add_argument("--data", default=str(ROOT / "results/server_data/mock_days.jsonl"))
    parser.add_argument("--starts-at", type=float, action="append", default=[])
    parser.add_argument("--seconds", type=float, default=20.0)
    parser.add_argument("--workers", type=int, default=8)
    args = parser.parse_args()
    cfg = json.loads((ROOT / "experiments/mapbench/maps" / f"{args.map}.json").read_text(encoding="utf-8-sig"))
    board = Board.from_dict(cfg)
    steps = cfg["daySteps"]
    sides = [("mình", ours(args.ours, len(steps)))]
    for s in args.starts_at or [None]:
        key, rows = theirs(cfg, args.question, args.team, args.data, s)
        sides.append((f"{args.team}@{int(key) if key else '?'}", rows))
    result = {}
    print("ngày bước | " + " | ".join(f"{name:>16}" for name, _ in sides) + "   (thực/trần)")
    for d in range(len(steps)):
        cells = []
        for name, rows in sides:
            starts, real = rows[d]
            bound, found, optimal = day_bound(board, starts, steps[d], args.seconds, args.workers, brands=True)
            result.setdefault(name, []).append({"real": real, "bound": bound, "optimal": optimal})
            cells.append(f"{real:3}/{bound:3}{'' if optimal else '?'} ({real - bound:+d})")
        print(f"{d + 1:4} {steps[d]:4} | " + " | ".join(f"{c:>16}" for c in cells), flush=True)
    for name, rows in result.items():
        print(f"{name:16} thực {sum(r['real'] for r in rows)} trần {sum(r['bound'] for r in rows)}")
    out = ROOT / "experiments/mapbench/results" / f"daygap_{args.question}.json"
    out.write_text(json.dumps(result, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
