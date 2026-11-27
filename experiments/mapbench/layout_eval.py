"""Đội hình trên Mock: điểm cả trận (solver thi, như client) của mọi vị trí xe tiếp tế so với đội hình `pick` chọn.

python3 -X utf8 experiments/mapbench/layout_eval.py [--maps Q01,Q03] [--seeds 1,2] [--jobs 2] [--threads 5] [--budget 4.5]

Mỗi map: đội hình 1 xe tiếp tế ở từng vị trí, cộng đội hình `hexudon pick` chọn (--pick-seconds, có thể 2 xe tiếp tế).
Mỗi đội hình × seed chạy chain_replay --starts 1 --chain <số ngày> (cả trận từ ngày 1). In tổng suất và suất 2 ngày đầu
(để xem 2 ngày đầu có đoán được thứ hạng cả trận không: nếu được thì chọn đội hình trong cửa sổ chọn xe bằng mô phỏng).
Kết quả: experiments/mapbench/results/layout_eval.json.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from hexudon.cpp_bridge import pick_kinds  # noqa: E402
from replay_positions import snapshots  # noqa: E402
from chain_replay import DATA, load_config  # noqa: E402


def run(q, kinds, seed, days, args):
    tag = f"lay_{q}_{''.join(map(str, kinds))}_s{seed}"
    cmd = [sys.executable, "-X", "utf8", str(ROOT / "experiments/mapbench/chain_replay.py"), q, "--starts", "1",
           "--chain", str(days), "--kinds", ",".join(map(str, kinds)), "--threads", str(args.threads),
           "--budget", str(args.budget), "--bin", args.bin, "--extra", f"--seed {seed}", "--tag", tag]
    subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    out = ROOT / "experiments/mapbench/results" / f"chain_{tag}.json"
    rows = json.loads(out.read_text(encoding="utf-8"))["rows"] if out.exists() else []
    if not rows:
        return None
    per_day = rows[0]["per_day"]
    return {"map": q, "kinds": kinds, "seed": seed, "total": sum(per_day), "first2": sum(per_day[:2]),
            "per_day": per_day}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--maps", default="Q01,Q02,Q03,Q04,Q05,Q06,Q11,Q18")
    parser.add_argument("--seeds", default="1,2")
    parser.add_argument("--jobs", type=int, default=2)
    parser.add_argument("--threads", type=int, default=5)
    parser.add_argument("--budget", type=float, default=4.5)
    parser.add_argument("--pick-seconds", type=float, default=20.0)
    parser.add_argument("--bin", default=str(ROOT / "cpp/hexudon.exe"))
    args = parser.parse_args()
    tasks, picks = [], {}
    for q in args.maps.split(","):
        starts_at, _ = snapshots(q, "78", str(DATA))
        cfg = load_config(q, starts_at)
        cars, days = len(cfg["agents"]), len(cfg["daySteps"])
        layouts = [[1 if i == r else 0 for i in range(cars)] for r in range(cars)]
        pick = pick_kinds(cfg, args.pick_seconds, ROOT / "experiments/mapbench/work" / f"lay_pick_{q}",
                          binary=args.bin, threads=args.threads * args.jobs)
        picks[q] = pick
        print(f"{q}: {cars} xe, {days} ngày, pick chọn {pick}", flush=True)
        if pick and pick not in layouts:
            layouts.append(pick)
        for kinds in layouts:
            for seed in map(int, args.seeds.split(",")):
                tasks.append((q, kinds, seed, days))
    results = []
    with ThreadPoolExecutor(args.jobs) as pool:
        for row in pool.map(lambda t: run(*t, args), tasks):
            if row:
                results.append(row)
                print(f"{row['map']} {''.join(map(str, row['kinds']))} s{row['seed']}: tổng {row['total']}, "
                      f"2 ngày đầu {row['first2']}", flush=True)
    (ROOT / "experiments/mapbench/results/layout_eval.json").write_text(
        json.dumps({"picks": picks, "rows": results}, ensure_ascii=False, indent=1), encoding="utf-8")
    for q in args.maps.split(","):
        by = {}
        for r in results:
            if r["map"] == q:
                by.setdefault(tuple(r["kinds"]), []).append((r["total"], r["first2"]))
        line = "  ".join(f"{''.join(map(str, k))}{'*' if list(k) == picks.get(q) else ''}:"
                         f"{sum(t for t, _ in v) / len(v):.1f}/{sum(f for _, f in v) / len(v):.1f}" for k, v in by.items())
        print(f"== {q} (TB cả trận / TB 2 ngày đầu; * = pick): {line}", flush=True)


if __name__ == "__main__":
    main()
