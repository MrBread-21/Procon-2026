"""Quét mọi đội hình một xe tiếp tế bằng đúng đường chạy theo ngày của client (run_day_bench.play), một lượt.

python -X utf8 experiments/mapbench/layout_sweep.py --tag lay6 --maps real_old_M_Q01 real_old_M_Q02 --threads 3
Kết quả: experiments/mapbench/results/<tag>.json (mỗi dòng: map, kinds, score, daily).
"""

import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from run_day_bench import BENCH, play  # noqa: E402


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--maps", nargs="+", required=True)
    parser.add_argument("--tag", required=True)
    parser.add_argument("--bin", default=str(BENCH.parents[1] / "cpp/hexudon_auto2.exe"))
    parser.add_argument("--budget", type=float, default=6.0)
    parser.add_argument("--threads", type=int, default=3)
    parser.add_argument("--flags", default="--auto 2 --rbeam 3 --rcands 4 --rdepth 2 --rkeep 2")
    args = parser.parse_args()
    out = BENCH / "results" / f"{args.tag}.json"
    rows = json.loads(out.read_text(encoding="utf-8")) if out.exists() else []
    done = {(r["map"], tuple(r["kinds"])) for r in rows}
    for name in args.maps:
        cfg = json.loads((BENCH / "maps" / f"{name}.json").read_text(encoding="utf-8-sig"))
        cars = len(cfg["agents"])
        for s in range(cars):
            kinds = [int(i == s) for i in range(cars)]
            if (name, tuple(kinds)) in done:
                continue
            folder = BENCH / "work" / args.tag / f"{name}_{s}"
            try:
                row = play(cfg, kinds, args.budget, args.threads, folder, str(Path(args.bin).resolve()),
                           args.flags.split())
            except Exception as error:
                row = {"error": f"{type(error).__name__}: {error}"}
            row.update(map=name, kinds=kinds)
            rows.append(row)
            out.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
            print(f"{name:18} xe tiếp tế {s}: {row.get('score')} lỗi {row.get('failures', row.get('error'))}", flush=True)


if __name__ == "__main__":
    main()
