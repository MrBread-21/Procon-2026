"""Bộ đo theo đúng đường đi của client thi: prep rồi gọi `hexudon day` từng ngày qua cpp_bridge.

python -X utf8 experiments/mapbench/run_day_bench.py --budget 2 --threads 4 --tag day_auto
Đội hình: lấy từ kết quả bench `solve` trước (--kinds-from, để so công bằng) hoặc `pick`.
--peer-seed N: giả lập portfolio hai máy. Mỗi ngày, sau khi máy A xong, chạy máy B (machine_b.peer_day, seed N,
--peer-threads luồng, cùng ngân sách) từ đúng file trạng thái của A, rồi A chọn bài như khi thi (CppSession.best).
Chạy tuần tự nên mỗi ngày tốn gấp đôi thời gian; máy B thật có 15 luồng nên số đo này thận trọng.
Kết quả: experiments/mapbench/results/<tag>.json.
"""

import argparse
import json
from pathlib import Path
import shutil
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
import subprocess
from hexudon.cpp_bridge import (CppSession, DEFAULT_FLAGS, auto_of, binary_for, pair_env, pair_name,  # noqa: E402
                                pick_kinds, prepare, short_pairs, write_problem)
from hexudon.machine_b import peer_day  # noqa: E402
from hexudon.model import Board, State  # noqa: E402
from hexudon.simulator import simulate_day  # noqa: E402

BENCH = ROOT / "experiments/mapbench"
FULL_PAIR = False
POLISH = 0.0  # --polish S: sau bài C++ mỗi ngày, giải lại chính xác từng xe (CP-SAT, ô cuối tự do, xăng thật), S giây/xe
SHORT_BUDGET, SHORT_FRAC = 0.0, 0.6  # --short-budget S: ngày mà ngày sau ngắn (< SHORT_FRAC × TB bước) được S giây
PEER_RUNS = 1  # --peer-runs: số seed máy B mỗi ngày (chạy lần lượt, mỗi seed đủ --peer-threads)  # --pair-full: máy B mạnh, dùng nguyên --pair-seconds cho mọi cặp


def frames(cfg, kinds, folder, binary, pair_bin, seconds, threads):
    """Giả lập máy B: tính khung mọi cặp ngày ngắn có hạn chót >= 2 trước ngày 1 (thời gian như khi thi)."""
    made = []
    problem = write_problem(cfg, folder)
    for a, b, deadline, patrols in short_pairs(cfg, kinds, folder, binary=binary):
        if deadline < 2:
            continue
        # Máy B có ~15 s (hiện đề) + 30 s (chọn xe) + 30 s mỗi ngày trước hạn chót; chừa 15 s để chép file.
        secs = seconds if FULL_PAIR else min(seconds, 30 + 30 * deadline)
        out = folder / pair_name(a, b)
        proc = subprocess.run([pair_bin, str(problem), str(patrols), str(a), str(b), str(secs), "1", str(out)],
                              capture_output=True, text=True, env=pair_env(cfg, patrols, threads),
                              timeout=secs + 60)
        if "KHÔNG" in proc.stdout and out.exists():
            out.unlink()
        made.append((a, b, secs, out.exists()))
    return made


def play(cfg, kinds, budget, threads, folder, binary, flags, pair_bin=None, pair_seconds=0, peer_seed=0,
         peer_threads=0, pair_from=None):
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    mode = prepare(cfg, kinds, folder, binary=binary, auto=auto_of(flags))  # như client: cùng --auto với cờ day
    made = frames(cfg, kinds, folder, binary, pair_bin, pair_seconds, threads) if pair_seconds else []
    if pair_from:  # khung có sẵn (pair_<a>_<b>.txt): như máy B đã gửi trước ngày 1
        for frame in sorted(Path(pair_from).glob("pair_*.txt")):
            shutil.copy(frame, folder / frame.name)
            made.append((frame.stem, "nạp"))
    players = cfg.get("players", 1) or 1
    board = Board.from_dict(dict(cfg, busyThreshold=cfg["busyThreshold"] * players,
                                 jammedThreshold=cfg["jammedThreshold"] * players))
    state = State.initial(board, kinds)
    daily, times, failures, sources, late, polished = [], [], [], [], [], []
    if peer_seed:
        peer_folder = folder / "peer"
        peer_problem = write_problem(cfg, peer_folder)
        base = list(flags) if len(flags) else list(DEFAULT_FLAGS)
        if "--seed" in base:
            i = base.index("--seed")
            del base[i:i + 2]
        peer_flags = base + ["--seed", str(peer_seed)]
    mean_steps = sum(board.day_steps) / len(board.day_steps)
    for day, steps in enumerate(board.day_steps):
        started = time.time()
        today = budget
        if SHORT_BUDGET and day + 1 < len(board.day_steps) and board.day_steps[day + 1] < SHORT_FRAC * mean_steps:
            today = max(budget, SHORT_BUDGET)
        session = CppSession(cfg, board, state, today, folder, binary=binary, threads=threads, flags=flags,
                             peer_dir=folder if peer_seed else None)
        actions = session.result()
        times.append(round(time.time() - started, 2))
        if actions is not None and session.process.returncode != 0:  # bị dừng/lỗi nhưng có bài ghi sớm (anytime)
            late.append(day + 1)
        if peer_seed:
            peer_day(binary_for(cfg, binary), peer_problem, session.state_path.read_bytes(), day, peer_folder, folder,
                     today, peer_threads or threads, peer_flags, runs=PEER_RUNS, parallel=False)
            actions, source, _ = session.best()
            sources.append(source)
        if POLISH and actions is not None:
            import day_polish
            day_polish.FREE_END, day_polish.LOOSE, day_polish.SIM_LOOSE = True, True, False
            base, best = day_polish.polish_day(board, state, actions, steps, 1, POLISH)
            if base is not None and best > base:
                actions = day_polish.polish_day.actions
                polished.append((day + 1, best[1] - base[1]))
        if actions is None:
            failures.append((day + 1, session.process.returncode))
            actions = [[-steps] for _ in kinds]
        result = simulate_day(board, state, actions, steps)
        daily.append(result.state.daily_sum - state.daily_sum)
        state = result.state
    row = {"score": list(state.score()), "daily": daily, "max_secs": max(times), "times": times, "failures": failures,
           "late": late, "frames": made, "mode": mode}
    if peer_seed:
        row["sources"] = "".join(sources)
    if POLISH:
        row["polished"] = polished
    return row


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--bin", default=str(ROOT / "cpp/hexudon.exe"))
    parser.add_argument("--maps", default="*.json")
    parser.add_argument("--budget", type=float, default=2.0)
    parser.add_argument("--threads", type=int, default=4)
    parser.add_argument("--flags", default="", help="Rỗng = cờ mặc định của cpp_bridge (--auto 1, beam)")
    parser.add_argument("--kinds-from", default=str(BENCH / "results/v0_2s.json"))
    parser.add_argument("--tag", default="day_auto")
    parser.add_argument("--map-dir", default=str(BENCH / "maps"))
    parser.add_argument("--pair-seconds", type=int, default=0, help="> 0: giả lập máy B tính khung trước ngày 1")
    parser.add_argument("--pair-bin", default=str(ROOT / "cpp/pair_study.exe"))
    parser.add_argument("--pair-full", action="store_true",
                        help="Dùng nguyên --pair-seconds (giả lập máy B 16 luồng ~ 8 luồng × 2 thời gian)")
    parser.add_argument("--peer-seed", type=int, default=0, help="> 0: portfolio hai máy, seed của máy B")
    parser.add_argument("--polish", type=float, default=0.0,
                        help="> 0: hậu xử lý mỗi ngày bằng day_polish (1 xe, ô cuối tự do, xăng thật), giây CP-SAT mỗi xe")
    parser.add_argument("--short-budget", type=float, default=0.0,
                        help="> 0: ngày mà ngày sau ngắn (< --short-frac × số bước TB) được chừng này giây thay vì --budget")
    parser.add_argument("--short-frac", type=float, default=0.6)
    parser.add_argument("--peer-runs", type=int, default=1, help="Số seed máy B mỗi ngày, gửi bài tốt nhất")
    parser.add_argument("--peer-threads", type=int, default=0, help="Luồng máy B (0 = bằng --threads)")
    parser.add_argument("--pair-from", help="Thư mục chứa khung có sẵn pair_<a>_<b>.txt (0-based), chép vào trước ngày 1; {map} = tên map")
    args = parser.parse_args()
    global FULL_PAIR, PEER_RUNS, POLISH, SHORT_BUDGET, SHORT_FRAC
    SHORT_BUDGET, SHORT_FRAC = args.short_budget, args.short_frac
    POLISH = args.polish
    FULL_PAIR = args.pair_full
    PEER_RUNS = args.peer_runs
    known = {}
    if args.kinds_from and Path(args.kinds_from).exists():
        known = {r["map"]: r.get("kinds") for r in json.loads(Path(args.kinds_from).read_text(encoding="utf-8"))}
    out = BENCH / "results" / f"{args.tag}.json"
    rows = []
    for path in sorted(Path(args.map_dir).glob(args.maps)):
        cfg = json.loads(path.read_text(encoding="utf-8-sig"))
        name = path.stem
        folder = BENCH / "work" / args.tag / name
        kinds = known.get(name) or pick_kinds(cfg, 20, folder, binary=args.bin, threads=args.threads) \
            or [int(i == 0) for i in range(len(cfg["agents"]))]
        started = time.time()
        try:
            row = play(cfg, kinds, args.budget, args.threads, folder, str(Path(args.bin).resolve()), args.flags.split(),
                       str(Path(args.pair_bin).resolve()), args.pair_seconds, args.peer_seed, args.peer_threads,
                       args.pair_from.format(map=name) if args.pair_from else None)
        except Exception as error:
            row = {"error": f"{type(error).__name__}: {error}"}
        row.update(map=name, kinds=kinds, secs=round(time.time() - started, 1),
                   d_ref=len({s["brand"] for s in cfg["spots"]}) * len(cfg["daySteps"]))
        rows.append(row)
        out.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"{name:24} {kinds} D_ref {row['d_ref']} | {row.get('score')} max {row.get('max_secs')}s/ngày "
              f"lỗi {row.get('failures', row.get('error'))} khung {row.get('frames')} D/ngày {row.get('daily')}"
              + (f" bài chọn {row['sources']}" if row.get("sources") else ""), flush=True)


if __name__ == "__main__":
    main()
