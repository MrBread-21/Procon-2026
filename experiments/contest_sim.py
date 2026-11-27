"""Mô phỏng trận thi thật nhiều đội trên một map: mọi đội cùng chạy, đường đi chung (simulate_match_day).

python -X utf8 experiments/contest_sim.py --map experiments/mapbench/maps/real_m28_q1.json --teams 30 \
    [--strong 9 --medium 10] [--our-budget auto] [--our-threads 7] [--peer-runs 3 --peer-threads 5] [--seed 1] [--tag x]

Luật như máy chủ: mỗi đội có kho hàng riêng (không tranh món), chỉ đường là chung: mức tắc của ô đường hôm nay theo
lượt xe trung bình mỗi đội ở ô đó trong 2 ngày trước (tổng / số đội), so với busyThreshold/jammedThreshold của đề.
Đội:
- mình: solver C++ như client thi (CppSession, cờ mặc định). --our-budget auto = như client: đề dễ 6 s, đề khó
  daySeconds - 4. --peer-runs N: thêm máy B (N seed portfolio, chạy sau A, A chọn bài như khi thi).
- strong: solver C++ của mình với seed khác, --strong-budget s, 1 luồng (đại diện đội mạnh), đội hình ngẫu nhiên 1 xe tiếp tế.
- medium: planner tour Python (--medium-seconds s). weak: greedy. Đội hình ngẫu nhiên 1 xe tiếp tế.
--teams 1 = đội mình chơi một mình (như Practice), để so.
Kết quả: experiments/results_contest_sim/<tag>.json (bảng xếp hạng cuối, D/Q từng ngày của mình).
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path
import random
import shutil
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from hexudon.cpp_bridge import DEFAULT_FLAGS, CppSession, auto_of, binary_for, pick_kinds, prepare, write_problem  # noqa: E402
from hexudon.machine_b import peer_day  # noqa: E402
from hexudon.model import Board, State  # noqa: E402
from hexudon.planner import plan_day  # noqa: E402
from hexudon.simulator import simulate_day, simulate_match_day  # noqa: E402

OUT = ROOT / "experiments/results_contest_sim"


def python_plan(job):
    board, state, steps, strategy, seconds, seed = job
    try:
        plan = plan_day(board, state, steps, strategy, seconds, seed=seed)
        return plan.actions
    except Exception:
        return None


def idle(state, steps):
    return [[-steps] for _ in state.agents]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--map", required=True)
    parser.add_argument("--teams", type=int, default=30)
    parser.add_argument("--strong", type=int, default=9)
    parser.add_argument("--medium", type=int, default=10)
    parser.add_argument("--our-budget", default="auto", help="auto (đề dễ 6 s, đề khó daySeconds-4) hoặc số giây")
    parser.add_argument("--our-threads", type=int, default=7)
    parser.add_argument("--our-flags", default="", help="cờ day của mình (rỗng = DEFAULT_FLAGS)")
    parser.add_argument("--our-kinds", default="", help="đội hình mình, vd 0,0,0,0,1 (rỗng = hexudon pick 15 s)")
    parser.add_argument("--peer-runs", type=int, default=0)
    parser.add_argument("--peer-threads", type=int, default=5)
    parser.add_argument("--pair-from", default="", help="thư mục khung pair_<a>_<b>.txt có sẵn cho đội mình")
    parser.add_argument("--our-players", type=int, default=0,
                        help="players trong đề đưa cho solver mình (0 = như map). Thi thật máy chủ báo số đội (Mock 45–59): "
                             "solver so lượt của riêng mình với busy × players, và auto2 chỉ HARD theo busy khi busy × players nhỏ")
    parser.add_argument("--strong-budget", type=float, default=2.0)
    parser.add_argument("--strong-jobs", type=int, default=9, help="số đội strong chạy cùng lúc (1 luồng mỗi đội)")
    parser.add_argument("--medium-seconds", type=float, default=1.0)
    parser.add_argument("--workers", type=int, default=8, help="tiến trình cho planner Python")
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--bin", default=str(ROOT / "cpp/hexudon.exe"))
    parser.add_argument("--tag", default="")
    args = parser.parse_args()

    cfg = json.loads(Path(args.map).read_text(encoding="utf-8-sig"))
    # Đề thi có players = số đội: máy chủ chia lượt xe trên ô đường cho players; solver dùng players để ước lưu
    # lượng đội khác (estimateOthers) và dự đoán tắc ngày sau. Ngưỡng giữ nguyên, simulate_match_day lấy trung bình.
    cfg = dict(cfg, players=args.teams)
    board = Board.from_dict(cfg)  # ngưỡng giữ nguyên: simulate_match_day chia lưu lượng cho số đội
    cars, days = len(cfg["agents"]), len(cfg["daySteps"])
    rng = random.Random(args.seed)
    tag = args.tag or f"{Path(args.map).stem}_t{args.teams}_s{args.seed}"
    work = ROOT / "experiments/mapbench/work" / f"csim_{tag}"
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True)
    binary = binary_for(cfg, args.bin)
    ocfg = dict(cfg, players=args.our_players) if args.our_players > 0 else cfg  # đề như đội mình thấy
    flags = args.our_flags.split() + list(DEFAULT_FLAGS) if args.our_flags else list(DEFAULT_FLAGS)
    flags = flags + ["--seed", str(args.seed)]

    our_kinds = ([int(k) for k in args.our_kinds.split(",")] if args.our_kinds
                 else pick_kinds(ocfg, 15.0, work / "pick", binary=args.bin, threads=args.our_threads)
                 or [0] * (cars - 1) + [1])
    teams = {"ours": ("ours", our_kinds)}
    n_strong = min(args.strong, args.teams - 1)
    n_medium = min(args.medium, args.teams - 1 - n_strong)
    for i in range(args.teams - 1):
        kind = "strong" if i < n_strong else "medium" if i < n_strong + n_medium else "weak"
        layout = [0] * cars
        layout[rng.randrange(cars)] = 1
        teams[f"{kind}{i:02d}"] = (kind, layout)

    mode = prepare(ocfg, our_kinds, work / "ours", binary=args.bin, auto=auto_of(flags))
    if args.pair_from and Path(args.pair_from).is_dir():
        for frame in Path(args.pair_from).glob("pair_*.txt"):
            shutil.copy(frame, work / "ours" / frame.name)
    for name, (kind, layout) in teams.items():
        if kind == "strong":
            prepare(cfg, layout, work / name, binary=args.bin, auto=auto_of(DEFAULT_FLAGS))
    if args.our_budget == "auto":
        secs = cfg.get("daySeconds") or [30.0] * days
        our_budget = [6.0 if mode == "easy" else s - 4.0 for s in secs]
    else:
        our_budget = [float(args.our_budget)] * days
    print(f"{tag}: {args.teams} đội ({n_strong} strong, {n_medium} medium, {args.teams - 1 - n_strong - n_medium} weak), "
          f"chế độ {mode}, đội hình mình {our_kinds}, ngân sách mình {our_budget[0]} s, peer {args.peer_runs}", flush=True)

    states = {name: State.initial(board, layout) for name, (kind, layout) in teams.items()}
    peer_problem = write_problem(ocfg, work / "ours" / "peer") if args.peer_runs else None
    ours_daily, started = [], time.time()
    with ProcessPoolExecutor(args.workers) as pool:
        for day, steps in enumerate(board.day_steps):
            orders = {}
            # 1) đội strong: chạy song song, mỗi đội 1 luồng
            strong = [n for n, (k, _) in teams.items() if k == "strong"]
            for i in range(0, len(strong), args.strong_jobs):
                batch = strong[i:i + args.strong_jobs]
                sessions = {n: CppSession(cfg, board, states[n], args.strong_budget, work / n, binary=args.bin,
                                          threads=1, flags=list(DEFAULT_FLAGS) + ["--seed", str(100 + int(n[-2:]))])
                            for n in batch}
                for n, s in sessions.items():
                    orders[n] = s.result()
            # 2) medium/weak: planner Python song song
            jobs = {n: (board, states[n], steps, "tour" if k == "medium" else "greedy",
                        args.medium_seconds if k == "medium" else 0.3, args.seed * 1000 + day)
                    for n, (k, _) in teams.items() if k in ("medium", "weak")}
            for n, actions in zip(jobs, pool.map(python_plan, jobs.values())):
                orders[n] = actions
            # 3) đội mình (một mình trên máy, như máy A), rồi máy B nếu có
            session = CppSession(ocfg, board, states["ours"], our_budget[day], work / "ours", binary=args.bin,
                                 threads=args.our_threads, flags=flags, peer_dir=(work / "ours") if args.peer_runs else None)
            actions = session.result()
            if args.peer_runs:
                peer_flags = list(DEFAULT_FLAGS) + ["--seed", str(args.seed + 1)]
                peer_day(binary, peer_problem, session.state_path.read_bytes(), day, work / "ours" / "peer",
                         work / "ours", our_budget[day], args.peer_threads, peer_flags, runs=args.peer_runs,
                         parallel=False)
                actions, _, _ = session.best()
            orders["ours"] = actions
            # kiểm tra từng bài, bài hỏng thì đứng yên
            for n in teams:
                if orders.get(n) is None or not simulate_day(board, states[n], orders[n], steps).valid:
                    orders[n] = idle(states[n], steps)
            result = simulate_match_day(board, states, orders, steps)
            if not result.valid:
                print(f"ngày {day + 1}: mô phỏng lỗi {result.errors[:2]}", flush=True)
                break
            before = states["ours"]
            states = result.states
            ours_daily.append((states["ours"].daily_sum - before.daily_sum, states["ours"].portions - before.portions))
            jams = sum(1 for v in states["ours"].traffic.values() if v == 2)
            busy = sum(1 for v in states["ours"].traffic.values() if v == 1)
            print(f"ngày {day + 1}: mình D {ours_daily[-1][0]} Q {ours_daily[-1][1]}; đường ngày sau: {busy} đông, "
                  f"{jams} tắc [{time.time() - started:.0f} s]", flush=True)
    table = sorted(((len(s.brands), s.daily_sum, s.portions, n) for n, s in states.items()), reverse=True)
    rank = next(i for i, row in enumerate(table, 1) if row[3] == "ours")
    print(f"== {tag}: mình {table[rank - 1][:3]} hạng {rank}/{len(table)}; top 5: "
          + ", ".join(f"{n} {u}/{d}/{q}" for u, d, q, n in table[:5]), flush=True)
    by_kind = {}
    for u, d, q, n in table:
        by_kind.setdefault(teams[n][0], []).append((d, q))
    print("   TB theo loại: " + ", ".join(f"{k} D {sum(d for d, _ in v) / len(v):.1f} Q {sum(q for _, q in v) / len(v):.1f}"
                                         for k, v in by_kind.items()), flush=True)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"{tag}.json").write_text(json.dumps({
        "args": vars(args), "mode": mode, "our_kinds": our_kinds, "our_daily": ours_daily, "rank": rank,
        "table": [{"team": n, "kind": teams[n][0], "U": u, "D": d, "Q": q} for u, d, q, n in table]},
        ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
