"""Chạy lại đoạn giữa trận từ một lượt bench có sẵn: phát lại bài các ngày trước --from-day, rồi lập bài mới.

python -X utf8 experiments/mapbench/tail_probe.py --src experiments/mapbench/work/q1f_1m_s1/real_m28_q1 \
    --map experiments/mapbench/maps/real_m28_q1.json --from-day 6 --to-day 8 --budget 120 --threads 7 \
    [--flags "..."] [--pair-from <thư mục khung>] --tag x

Practice là tất định nên phát lại cpp_XX.txt của --src (ngày 1..from-day-1) cho đúng trạng thái đầu ngày from-day
(kiểm tra D từng ngày khớp log của --src). Sau đó gọi `hexudon day` (CppSession, như client) cho ngày from-day..to-day
với --budget giây, in D/Q từng ngày. Dùng để đo trần của đoạn ngày khó (vd ngày 7–8 của m28_q1) khi cho thêm thời gian
hoặc đổi cờ, mà không phải chạy lại cả trận.
--warmup N (mặc định 1): lập thêm N ngày trước --from-day (không tính vào tổng). Lượt thật mỗi ngày có warm.txt (kế hoạch
ngày sau do beam hôm trước để lại, solver chỉ nhận khi trạng thái khớp dự đoán) nên ngày đầu đoạn đo không có warm thì
thấp: Q1 ngày 5–8 từ state lanC_1128_2334/2226, 4 luồng 28 s, 6 lượt mỗi bên: không warm-up TB 120,7 (ngày 5 = 32 ở
1/25 lượt), warm-up 1 ngày TB 122,0 (ngày 5 = 32 ở 3/6), lượt thật 124. --warmup 0 = như trước.
Kết quả: experiments/mapbench/results/tail_<tag>.json.
"""
import argparse
import json
from pathlib import Path
import shutil
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from hexudon.cpp_bridge import CppSession, DEFAULT_FLAGS, auto_of, prepare, read_actions  # noqa: E402
from hexudon.model import Board, State  # noqa: E402
from hexudon.simulator import simulate_day  # noqa: E402


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--src", required=True, help="thư mục lượt bench (cpp_XX.txt, state_01.txt)")
    parser.add_argument("--map", required=True)
    parser.add_argument("--from-day", type=int, required=True, help="ngày bắt đầu lập lại (1-based)")
    parser.add_argument("--to-day", type=int, default=0, help="ngày cuối lập lại (0 = hết trận)")
    parser.add_argument("--warmup", type=int, default=1, help="số ngày lập thêm trước --from-day để có warm (không tính)")
    parser.add_argument("--budget", type=float, default=26.0)
    parser.add_argument("--threads", type=int, default=7)
    parser.add_argument("--flags", default="", help="cờ day (rỗng = DEFAULT_FLAGS)")
    parser.add_argument("--pair-from", default="", help="thư mục có pair_<a>_<b>.txt để nạp")
    parser.add_argument("--bin", default=str(ROOT / "cpp/hexudon.exe"))
    parser.add_argument("--tag", required=True)
    args = parser.parse_args()

    src = Path(args.src)
    cfg = json.loads(Path(args.map).read_text(encoding="utf-8-sig"))
    players = cfg.get("players", 1) or 1
    board = Board.from_dict(dict(cfg, busyThreshold=cfg["busyThreshold"] * players,
                                 jammedThreshold=cfg["jammedThreshold"] * players))
    kinds = next([int(x) for x in line.split()[1:]] for line in (src / "state_01.txt").read_text().splitlines()
                 if line.startswith("kinds"))
    state = State.initial(board, kinds)
    replay = []
    start = max(1, args.from_day - max(0, args.warmup))  # ngày đầu tiên lập lại (1-based)
    for day in range(start - 1):
        actions = read_actions(src / f"cpp_{day + 1:02d}.txt", len(kinds))
        result = simulate_day(board, state, actions, board.day_steps[day])
        if not result.valid:
            raise SystemExit(f"phát lại ngày {day + 1} lỗi: {result.errors[:2]}")
        replay.append(result.state.daily_sum - state.daily_sum)
        state = result.state
    print(f"{args.tag}: phát lại ngày 1..{start - 1} từ {src}: D {replay}, đội hình {kinds}"
          f"{f', warm-up ngày {start}..{args.from_day - 1}' if start < args.from_day else ''}", flush=True)

    folder = ROOT / "experiments/mapbench/work" / f"tail_{args.tag}"
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    flags = args.flags.split() if args.flags else list(DEFAULT_FLAGS)
    prepare(cfg, kinds, folder, binary=args.bin, auto=auto_of(flags))
    if args.pair_from:
        for frame in Path(args.pair_from).glob("pair_*.txt"):
            shutil.copy(frame, folder / frame.name)
    last = args.to_day or len(board.day_steps)
    rows = []
    for day in range(start - 1, last):
        started = time.time()
        session = CppSession(cfg, board, state, args.budget, folder, binary=args.bin, threads=args.threads, flags=flags)
        actions = session.result()
        if actions is None:
            actions = [[-board.day_steps[day]] for _ in kinds]
        result = simulate_day(board, state, actions, board.day_steps[day])
        d, q = result.state.daily_sum - state.daily_sum, result.state.portions - state.portions
        fuel = [a.fuel for a in result.state.agents if a.kind == 0]
        rows.append({"day": day + 1, "D": d, "Q": q, "secs": round(time.time() - started, 1), "fuel_end": fuel,
                     "warmup": day + 1 < args.from_day})
        print(f"  ngày {day + 1}{' (warm-up)' if day + 1 < args.from_day else ''}: D {d} Q {q} ({rows[-1]['secs']} s), "
              f"xăng cuối ngày {fuel}", flush=True)
        state = result.state
    measured = [r for r in rows if not r["warmup"]]
    total = sum(r["D"] for r in measured)
    print(f"== {args.tag}: ngày {args.from_day}-{last} D {[r['D'] for r in measured]} = {total}, "
          f"Q {sum(r['Q'] for r in measured)}", flush=True)
    out = ROOT / "experiments/mapbench/results" / f"tail_{args.tag}.json"
    out.write_text(json.dumps({"args": vars(args), "replay": replay, "rows": rows}, ensure_ascii=False, indent=1),
                   encoding="utf-8")


if __name__ == "__main__":
    main()
