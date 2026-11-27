"""Chuỗi N ngày từ trạng thái đầu ngày của một đội khác trên Mock: chấm quyết định cuối ngày của solver mình.

python -X utf8 experiments/mapbench/chain_replay.py Q02 Q03 Q05 Q06 --chain 2 [--team 78] [--budget 4.5] [--threads 5]
    [--extra "<cờ day ghi đè>"] [--starts 1,5] [--kinds 0,0,1,0,0,0] [--tag base]

Với mỗi ngày bắt đầu t: lấy vị trí/xăng đầu ngày t của đội đó (results/server_data/data/mock_days.jsonl), chạy
solver mình N ngày liền qua CppSession (đúng đường client thi), ngày sau xuất phát từ trạng thái mình tự đi tới
(simulate_day), cộng suất N ngày rồi so với suất của đội đó trong cùng N ngày.
- --chain 1 giống replay_positions (chỉ định tuyến trong ngày).
- --chain 2 thêm đúng một quyết định cuối ngày (vị trí/xăng sang ngày sau): chỗ mình thua DAU 2 cả trận.
- --starts 1 --chain 10 --kinds ...: cả trận từ ngày 1 với một đội hình cho trước (so đội hình).
Đường coi như thông (Mock: ngưỡng tắc nhân số đội = 59); loại đã có = mọi loại từ ngày 2 (như replay_positions).
Kết quả: experiments/mapbench/results/chain_<tag>.json.
"""
import argparse
import json
from pathlib import Path
import shutil
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from hexudon.cpp_bridge import DEFAULT_FLAGS, CppSession, auto_of, prepare  # noqa: E402
from hexudon.model import Agent, Board, State  # noqa: E402
from hexudon.simulator import simulate_day  # noqa: E402
from replay_positions import snapshots  # noqa: E402

DATA = ROOT / "results/server_data/data/mock_days.jsonl"


def load_config(question, starts_at):
    path = DATA.parent / "configs" / f"{question}_{int(starts_at)}.json"
    if not path.exists():
        path = ROOT / f"experiments/mapbench/maps/real_old_M_{question}.json"
    return json.loads(path.read_text(encoding="utf-8-sig"))


def run_question(question, args, flags):
    starts_at, snap = snapshots(question, args.team, str(DATA))
    if not snap:
        print(f"{question}: chưa có ảnh chụp của đội {args.team}", flush=True)
        return []
    cfg = load_config(question, starts_at)
    players = cfg.get("players", 1) or 1
    board = Board.from_dict(dict(cfg, busyThreshold=cfg["busyThreshold"] * players,
                                 jammedThreshold=cfg["jammedThreshold"] * players))
    their_kinds = [0 if k == "patrol" else 1 for k in next(iter(snap.values()))[2]]
    kinds = [int(k) for k in args.kinds.split(",")] if args.kinds else their_kinds
    every = {s["brand"] for s in cfg["spots"]}
    days = len(board.day_steps)
    base = ROOT / "experiments/mapbench/work" / f"chain_{args.tag}_{question}"
    shutil.rmtree(base, ignore_errors=True)
    mode = prepare(cfg, kinds, base / "prep", binary=args.bin, auto=auto_of(flags))
    starts = [int(s) for s in args.starts.split(",")] if args.starts else range(1, days - args.chain + 2)
    if args.short_next:  # chỉ các ngày t mà ngày t+1 ngắn (< frac × số bước trung bình)
        mean = sum(board.day_steps) / days
        starts = [t for t in starts if t < days and board.day_steps[t] < args.short_next * mean]
    rows = []
    for t in starts:
        last = t + args.chain - 1
        if last > days or (t > 1 and t - 1 not in snap) or (t > 1 and last not in snap):
            continue
        if t == 1:
            state = State.initial(board, kinds)
            before = 0
        else:
            if args.kinds and kinds != their_kinds:
                continue  # đội hình khác thì vị trí giữa trận của đội kia không dùng được
            cells, fuel, _, before = snap[t - 1]
            agents = [Agent(k, c, (f if f is not None else 0) if k == 0 else 0) for k, c, f in zip(kinds, cells, fuel)]
            state = State(agents, brands=set(every), day=t - 1)
        folder = base / f"t{t:02d}"
        folder.mkdir(parents=True, exist_ok=True)
        shutil.copy(base / "prep" / "cache.bin", folder / "cache.bin")
        ours, per_day, ends = 0, [], []
        for d in range(t, last + 1):
            session = CppSession(cfg, board, state, args.budget, folder, binary=args.bin, threads=args.threads,
                                 flags=flags)
            actions = session.result()
            steps = board.day_steps[d - 1]
            if actions is None:
                actions = [[-steps] for _ in kinds]
            result = simulate_day(board, state, actions, steps)
            if not result.valid:
                print(f"{question} ngày {d}: bài không hợp lệ {result.errors[:2]}", flush=True)
                break
            gained = result.state.portions - state.portions
            per_day.append(gained)
            ours += gained
            state = result.state
            ends.append([[a.pos, a.fuel] for a in state.agents])
        theirs = snap[last][3] - before if last in snap else 0  # ngày 1: ảnh chụp đội kia có thể thiếu
        their_ends = [[[c, f] for c, f in zip(snap[d][0], snap[d][1])] for d in range(t, last + 1) if d in snap]
        their_start = [[c, f] for c, f in zip(snap[t - 1][0], snap[t - 1][1])] if t > 1 else None
        rows.append({"question": question, "start": t, "ours": ours, "theirs": theirs, "per_day": per_day,
                     "start_cells": their_start, "ends": ends, "their_ends": their_ends})
        print(f"{question} t={t} ({args.chain} ngày) kinds {''.join(map(str, kinds))}: mình {ours} / đội {args.team} "
              f"{theirs} ({ours - theirs:+d}) "
              f"{per_day}", flush=True)
    print(f"{question} [{mode}] tổng: mình {sum(r['ours'] for r in rows)} / họ {sum(r['theirs'] for r in rows)}",
          flush=True)
    return rows


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("questions", nargs="+")
    parser.add_argument("--team", default="78")
    parser.add_argument("--chain", type=int, default=2)
    parser.add_argument("--budget", type=float, default=4.5, help="giây mỗi ngày (khi thi map dễ: ~4,5 s)")
    parser.add_argument("--threads", type=int, default=5)
    parser.add_argument("--extra", default="", help="cờ day đứng trước DEFAULT_FLAGS (ghi đè), vd \"--rdepth 3\"")
    parser.add_argument("--starts", default="", help="chỉ các ngày bắt đầu này, vd 1,5")
    parser.add_argument("--kinds", default="", help="đội hình 0 = tuần tra, 1 = tiếp tế (chỉ dùng với ngày bắt đầu 1)")
    parser.add_argument("--short-next", type=float, default=0.0,
                        help="> 0: chỉ ngày bắt đầu t mà ngày t+1 ngắn hơn frac × số bước trung bình (vd 0.6)")
    parser.add_argument("--bin", default=str(ROOT / "cpp/hexudon.exe"))
    parser.add_argument("--tag", default="base")
    args = parser.parse_args()
    flags = args.extra.split() + list(DEFAULT_FLAGS)
    started = time.time()
    rows = []
    for q in args.questions:
        rows += run_question(q, args, flags)
    ours, theirs = sum(r["ours"] for r in rows), sum(r["theirs"] for r in rows)
    print(f"== {args.tag}: mình {ours} / họ {theirs} ({ours - theirs:+d}) trên {len(rows)} chuỗi, "
          f"{time.time() - started:.0f} s", flush=True)
    out = ROOT / "experiments/mapbench/results" / f"chain_{args.tag}.json"
    out.write_text(json.dumps({"args": vars(args), "rows": rows}, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
