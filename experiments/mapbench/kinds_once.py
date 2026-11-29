"""Chọn đội hình một lần bằng `hexudon pick` (như client) rồi lưu, để các cấu hình đo cùng đội hình.

python -X utf8 experiments/mapbench/kinds_once.py --maps "real_m28_q*" --out experiments/mapbench/results/kinds_prac.json
"""

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from hexudon.cpp_bridge import pick_kinds  # noqa: E402


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--maps", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--seconds", type=float, default=16.0, help="Như client: ~55%% của 30 s chọn xe")
    parser.add_argument("--threads", type=int, default=7)
    parser.add_argument("--map-dir", default=str(ROOT / "experiments/mapbench/maps"))
    args = parser.parse_args()
    rows = []
    for path in sorted(Path(args.map_dir).glob(args.maps + ".json")):
        cfg = json.loads(path.read_text(encoding="utf-8-sig"))
        folder = ROOT / "experiments/mapbench/work/kinds_once" / path.stem
        folder.mkdir(parents=True, exist_ok=True)
        kinds = pick_kinds(cfg, args.seconds, folder, threads=args.threads)
        print(path.stem, kinds, flush=True)
        rows.append({"map": path.stem, "kinds": kinds})
    Path(args.out).write_text(json.dumps(rows, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
