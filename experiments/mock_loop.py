"""
Mock Contest: chơi liên tục, mỗi lần một câu (đủ luồng), ghi bảng xếp hạng từng vòng.

    python -X utf8 experiments/mock_loop.py [--match 14] [--questions Q01 Q03 ...] [--rounds N]

- Hỏi trạng thái mọi câu mỗi 3 giây; câu nào vừa mở bước chọn xe (còn >= --min-select giây) thì vào
  chơi trọn vòng bằng `play_match.py --algorithm cpp --mode timed`, ưu tiên câu chơi ít lần nhất.
- Vòng xong đọc /api/game/result ngay (trước khi câu tự reset), ghi results/mock_rounds/rankings.jsonl
  và in bảng: hạng của mình, số đội có điểm, các đội đứng trên.
- Chỉ một client nộp cho mỗi câu; không reset gì (Mock tự reset).
- --any-order: vào ngay câu nào mở chọn xe trước (trong --questions), không xoay vòng theo số lần đã chơi. Dùng để
  đấu cùng các đội khác: máy chủ giấu đội nào đã chọn xe cho tới khi vòng bắt đầu, nên chỉ có thể vào mọi vòng của
  các câu họ hay chơi.
"""
import argparse
from datetime import datetime
import json
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from hexudon.live_api import LiveAPI, list_matches  # noqa: E402

OUT = ROOT / "results" / "mock_rounds"
LIVE = ROOT / "results" / "live"



def publish(path, text):
    """Ghi file cho máy B đọc qua thư mục chia sẻ; máy B đang mở file thì Windows chặn đổi tên, nên thử lại."""
    tmp = path.with_suffix(".tmp")
    tmp.write_text(text, encoding="utf-8")
    for _ in range(20):
        try:
            tmp.replace(path)
            return
        except PermissionError:
            time.sleep(0.25)
    path.write_text(text, encoding="utf-8")

def ranking(api, game_id):
    detail = api.request("GET", "/api/game/result", game_id=game_id, timeout=10)["detail"]
    rows = [(str(t), d) for t, d in detail.items() if d and d.get("days_submitted")]
    rows.sort(key=lambda r: (-r[1]["distinct_types"], -r[1]["cumulative_daily_types"],
                             -r[1]["total_servings"], r[1]["cumulative_response_time"]))
    return rows


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--match", type=int, default=14)
    parser.add_argument("--questions", nargs="*", help="Chỉ chơi các câu này (mặc định mọi câu)")
    parser.add_argument("--rounds", type=int, default=0, help="Số vòng rồi dừng (0 = chạy mãi)")
    parser.add_argument("--min-select", type=float, default=22.0)
    parser.add_argument("--threads", type=int, default=8)
    parser.add_argument("--algorithm", default="cpp", help="cpp | tour | greedy (greedy: nhẹ CPU, điểm thấp)")
    parser.add_argument("--seconds", type=float, default=0, help="> 0: trần giây lập kế hoạch mỗi ngày")
    parser.add_argument("--cpp-bin", help="Solver C++ (mặc định của client)")
    parser.add_argument("--cpp-easy-seconds", type=float, help="Giây C++ mỗi ngày ở đề dễ (--auto 2)")
    parser.add_argument("--cpp-flags", default="", help="Cờ solver C++ mode day (rỗng = mặc định client)")
    parser.add_argument("--peer", action="store_true",
                        help="Hai máy: máy B chạy experiments/practice_loop_b.py trỏ vào thư mục chia sẻ results/live")
    parser.add_argument("--any-order", action="store_true",
                        help="Vào câu nào mở chọn xe trước, không xoay vòng theo số lần đã chơi")
    args = parser.parse_args()
    api = LiveAPI(str(ROOT / ".env"))
    match = next(m for m in list_matches(api) if m["id"] == args.match)
    names = {str(t["id"]): t["name"] for t in match["teams"]}
    me = str(api.team_id)
    questions = {q["name"]: q["id"] for q in match["questions"]
                 if not args.questions or q["name"] in args.questions}
    played = {name: 0 for name in questions}
    OUT.mkdir(parents=True, exist_ok=True)
    log = (OUT / "rankings.txt").open("a", encoding="utf-8")

    def say(text):
        print(text, flush=True)
        log.write(text + "\n")
        log.flush()

    say(f"== {datetime.now():%d/%m %H:%M:%S} bắt đầu, trận {args.match}, câu {list(questions)}, "
        f"{args.algorithm}, {args.threads} luồng, {args.seconds or 'đủ'} s/ngày, cờ C++ '{args.cpp_flags or 'mặc định'}'")
    rounds = 0
    while not args.rounds or rounds < args.rounds:
        ready = []
        for name, gid in questions.items():
            try:
                state = api.request("GET", "/api/game/state", game_id=gid, timeout=10)
            except Exception:
                continue
            left = state.get("selection_deadline_in")
            # Chỉ vào câu chơi ít lần nhất: mọi câu được chơi một lượt trước khi lặp lại câu nào.
            if not args.any_order and played[name] > min(played.values()):
                continue
            if state.get("status") == "selecting_agents" and left is not None and left >= args.min_select:
                ready.append((played[name], name, gid))
        if not ready:
            time.sleep(3)
            continue
        _, name, gid = min(ready)
        stamp = datetime.now().strftime("%m%d_%H%M%S")
        started = time.time()
        say(f"-- {datetime.now():%H:%M:%S} vào {name}")
        run_dir, mode = OUT / f"{stamp}_{name}", ["--single-machine"]
        if args.peer and args.algorithm == "cpp":
            # máy B (practice_loop_b.py) đọc file này qua thư mục chia sẻ: thư mục, game_id, loại trận
            tag = f"loop_{stamp}_{name}"
            run_dir, mode = LIVE / tag, ["--peer-dir"]
            LIVE.mkdir(parents=True, exist_ok=True)
            publish(LIVE / "loop_cur.txt", f"{tag} {gid} timed\n")
        with (OUT / f"{stamp}_{name}.log").open("w", encoding="utf-8") as client_log:
            subprocess.run([sys.executable, "-X", "utf8", str(ROOT / "play_match.py"), gid, "--algorithm", args.algorithm,
                            "--mode", "timed", "--cpp-threads", str(args.threads),
                            "--run-dir", str(run_dir),
                            *([f"--cpp-flags={args.cpp_flags}"] if args.cpp_flags else []),
                            *(["--seconds", str(args.seconds)] if args.seconds > 0 else []),
                            *(["--workers", "1"] if args.algorithm != "cpp" else []),
                            *(mode if args.algorithm == "cpp" else []),
                            *(["--cpp-bin", args.cpp_bin] if args.cpp_bin else []),
                            *(["--cpp-easy-seconds", str(args.cpp_easy_seconds)] if args.cpp_easy_seconds else [])],
                           cwd=ROOT, stdout=client_log, stderr=subprocess.STDOUT)
        played[name] += 1
        rounds += 1
        try:
            rows = ranking(api, gid)
        except Exception as error:
            say(f"   {name}: không đọc được kết quả ({error})")
            continue
        rank = next((i for i, (t, _) in enumerate(rows, 1) if t == me), None)
        mine = next((d for t, d in rows if t == me), None)
        score = lambda d: f"{d['distinct_types']}/{d['cumulative_daily_types']}/{d['total_servings']}"
        above = ", ".join(f"{names.get(t, t)} {score(d)}" for t, d in rows[:(rank or 1) - 1][:5])
        say(f"   {name}: mình {score(mine) if mine else 'KHÔNG CÓ ĐIỂM'} "
            f"({mine['cumulative_response_time'] if mine else '-'} s), hạng {rank}/{len(rows)} đội có điểm"
            f"{'; trên mình: ' + above if above else ''} [{time.time() - started:.0f} s]")
        with (OUT / "rankings.jsonl").open("a", encoding="utf-8") as handle:
            handle.write(json.dumps({"time": stamp, "question": name, "game_id": gid, "me": me,
                                     "rows": [{"team": t, "name": names.get(t, t), **d} for t, d in rows]},
                                    ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
