"""Bước chạy mẫu cho build PGO (cpp/build.sh): chạy solver đã gắn đo profile vài ngày trên các map có sẵn trong repo.

    python cpp/pgo_train.py <hexudon gắn đo> <thư mục tạm>

Mỗi map chạy ngày 1 rồi ngày 2 (có warm, chuỗi kế hoạch) với cờ thi DEFAULT_FLAGS, 3 s mỗi ngày, đủ luồng; gồm một
đề khó (Practice Q1, đặt trước đường) và hai đề dễ (Practice Q2, Mock Q03) để profile phủ cả hai chế độ.
"""
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from hexudon.cpp_bridge import DEFAULT_FLAGS, read_actions, state_text, write_problem  # noqa: E402
from hexudon.model import Board, State  # noqa: E402
from hexudon.simulator import simulate_day  # noqa: E402

CASES = (("real_m28_q1", [0, 0, 0, 0, 1]), ("real_m28_q2", [0, 1, 0, 0, 0]), ("srv_M_Q03", [0, 0, 1, 0, 0]))


def main():
    exe, work = str(Path(sys.argv[1]).resolve()), Path(sys.argv[2]).resolve()
    threads = str(os.cpu_count() or 4)
    for name, kinds in CASES:
        config = json.loads((ROOT / "experiments/mapbench/maps" / f"{name}.json").read_text(encoding="utf-8-sig"))
        board = Board.from_dict(config)
        folder = work / name
        problem = write_problem(config, folder)
        state = State.initial(board, kinds)
        for day in range(2):
            (folder / "state.txt").write_text(state_text(state), encoding="utf-8")
            subprocess.run([exe, "day", str(problem), str(folder / "state.txt"), str(folder / "out.txt"),
                            "--budget-ms", "3000", "--threads", threads, "--cache", str(folder / "cache.bin"),
                            "--warm", str(folder / "warm.txt"), *DEFAULT_FLAGS],
                           check=True, capture_output=True, timeout=120)
            actions = read_actions(folder / "out.txt", len(kinds))
            state = simulate_day(board, state, actions, board.day_steps[day]).state
        print(f"pgo: {name} xong 2 ngày", flush=True)


if __name__ == "__main__":
    main()
