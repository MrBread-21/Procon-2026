"""Chạy lại ngày trước cặp ngày ngắn (và ngày đầu cặp) từ đúng trạng thái của một lượt đã chơi, với nhiều biến thể cờ.

python -X utf8 experiments/mapbench/day_pair_probe.py results/live/p_1125_1747_Q4 --map real_m28_q4 --days 4,5 \
    --variant base= --variant b40="--budget 40" --seeds 1,2

Dựng lại trạng thái đầu ngày đầu tiên trong --days bằng cách mô phỏng các lệnh cpp_XX.txt đã nộp (Practice một đội nên
mô phỏng khớp máy chủ), chép cache/khung của lượt đó, rồi cho solver chạy các ngày trong --days nối tiếp. In số loại và
suất từng ngày: biết được ngày trước cặp có để xe ở vị trí cứu được ngày đầu cặp hay không.
"""

import argparse
import json
from pathlib import Path
import shlex
import shutil
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from hexudon.cpp_bridge import CppSession, DEFAULT_FLAGS, read_actions  # noqa: E402
from hexudon.model import Board, State  # noqa: E402
from hexudon.simulator import simulate_day  # noqa: E402


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("run", help="thư mục lượt đã chơi (có cpp/cpp_XX.txt, cpp/state_01.txt, cache, khung)")
    parser.add_argument("--map", required=True, help="tên map trong experiments/mapbench/maps")
    parser.add_argument("--days", default="4,5", help="các ngày chạy lại, liên tiếp, đánh số từ 1")
    parser.add_argument("--variant", action="append", default=[],
                        help='tên=cờ thêm; "--budget N" trong cờ đổi ngân sách giây (mặc định 25)')
    parser.add_argument("--seeds", default="1")
    parser.add_argument("--threads", type=int, default=4)
    parser.add_argument("--bin", default=str(ROOT / "cpp/hexudon.exe"))
    args = parser.parse_args()
    run = Path(args.run) / "cpp"
    cfg = json.loads((ROOT / "experiments/mapbench/maps" / f"{args.map}.json").read_text(encoding="utf-8-sig"))
    players = cfg.get("players", 1) or 1
    board = Board.from_dict(dict(cfg, busyThreshold=cfg["busyThreshold"] * players,
                                 jammedThreshold=cfg["jammedThreshold"] * players))
    kinds = [int(x) for x in (run / "state_01.txt").read_text(encoding="utf-8").splitlines()[1].split()[1:]]
    days = [int(d) for d in args.days.split(",")]
    state = State.initial(board, kinds)
    for d in range(1, days[0]):  # các lệnh đã nộp trước ngày đầu tiên
        actions = read_actions(run / f"cpp_{d:02d}.txt", len(kinds))
        result = simulate_day(board, state, actions, board.day_steps[d - 1])
        if not result.valid:
            sys.exit(f"lệnh ngày {d} không hợp lệ khi mô phỏng lại")
        state = result.state
    start = state
    print(f"kinds {kinds}; đầu ngày {days[0]}: vị trí {[a.pos for a in start.agents]} xăng {[a.fuel for a in start.agents]}")
    for spec in args.variant or ["base="]:
        name, _, extra = spec.partition("=")
        extra = shlex.split(extra)
        budget = 25.0
        if "--budget" in extra:
            i = extra.index("--budget")
            budget = float(extra[i + 1])
            del extra[i:i + 2]
        for seed in args.seeds.split(","):
            folder = ROOT / "experiments/mapbench/work/probe" / f"{name}_s{seed}"
            shutil.rmtree(folder, ignore_errors=True)
            folder.mkdir(parents=True)
            for f in list(run.glob("cache.bin*")) + [p for p in run.glob("pair_*.txt")]:
                shutil.copy(f, folder / f.name)
            flags = [*DEFAULT_FLAGS, "--seed", seed, *extra]
            state, row = start, []
            for d in days:
                session = CppSession(cfg, board, state, budget, folder, binary=args.bin, threads=args.threads,
                                     flags=flags)
                actions = session.result()
                if actions is None:
                    row.append(f"ngày {d}: lỗi")
                    break
                result = simulate_day(board, state, actions, board.day_steps[d - 1])
                look = next((l for l in (folder / f"cpp_{d:02d}.log").read_text(encoding="utf-8").splitlines()
                             if l.lstrip().startswith("[") and "L1:" in l), "")
                l1 = look.split("L1:")[1].split()[0] if look else "?"
                row.append(f"ngày {d}: {result.state.daily_sum - state.daily_sum - 0} (L1 {l1})")
                state = result.state
            print(f"{name:10} seed {seed}: " + " | ".join(row), flush=True)


if __name__ == "__main__":
    main()
