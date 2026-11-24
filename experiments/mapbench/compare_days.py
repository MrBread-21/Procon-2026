"""So Q theo ngày của các đội trên Mock (results/mock_rounds/harvest_days.jsonl) với bench của mình.

python -X utf8 experiments/mapbench/compare_days.py Q03 [--tag auto2_6s_7t] [--team "78"]
Q ngày d của đội = servings(d) − servings(d−1) lấy từ ảnh chụp lúc máy chủ sang ngày; bench lấy dòng
"score" của cpp_XX.txt trong experiments/mapbench/work/<tag>/real_old_M_<câu>.
"""

import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def bench_days(tag, question):
    work = ROOT / "experiments/mapbench/work" / tag / f"real_old_M_{question}"
    out = []
    for path in sorted(work.glob("cpp_*.txt")):
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.startswith("score "):
                out.append(int(line.split()[2]))
    return out


def harvest_days(question):
    """[(thời điểm bắt đầu, đội, {days_submitted: servings})]: một mục mỗi vòng của mỗi đội.

    Ảnh chụp ghi theo thứ tự thời gian; days_submitted giảm (hoặc game_id đổi) nghĩa là vòng mới.
    """
    runs, current = [], {}
    path = ROOT / "results/mock_rounds/harvest_days.jsonl"
    for line in path.read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        if row.get("question") != question:
            continue
        for team, info in row.get("teams", {}).items():
            day, run = info["days_submitted"], current.get(team)
            gid = row.get("game_id")
            if run is None or day < max(run[2]) or (gid and run[3] and gid != run[3]):
                run = [row["time"], team, {}, gid]
                runs.append(run)
                current[team] = run
            run[2][day] = info["servings"]
    return [(t, team, seen) for t, team, seen, _ in runs]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("question")
    parser.add_argument("--tag", default="auto2_6s_7t")
    parser.add_argument("--team", help="Chỉ đội này (mặc định mọi đội)")
    args = parser.parse_args()
    ours = bench_days(args.tag, args.question)
    print(f"bench {args.tag}: {ours} tổng {sum(ours)}")
    for key, team, seen in harvest_days(args.question):
        if args.team and team != args.team:
            continue
        days = [seen[d] - seen.get(d - 1, 0) if d in seen and (d == 1 or d - 1 in seen) else None
                for d in range(1, len(ours) + 1)]
        diff = [None if x is None else x - o for x, o in zip(days, ours)]
        print(f"{key} đội {team}: {days} | hơn bench {diff}")


if __name__ == "__main__":
    main()
