"""Mock Contest với bản thi hai máy trên một PC: mỗi vòng chạy máy A (play_match --peer-dir) cùng máy B (machine_b).

    python -X utf8 experiments/mock_2m.py [--match 14] [--questions Q01 Q03 ...] [--rounds 8] [--a-threads 4] [--b-threads 4]

- Như mock_loop.py: hỏi trạng thái mọi câu mỗi 3 s, câu nào vừa mở bước chọn xe (còn >= --min-select giây) thì vào,
  ưu tiên câu chơi ít lần nhất; vòng xong đọc /api/game/result, ghi results/mock_rounds/rankings.jsonl.
- Máy B (chỉ GET, không nộp) chạy trước máy A, ghi bài vào thư mục cpp của vòng; xong vòng thì dừng B.
- --b-threads 0: chỉ máy A (một máy, --single-machine).
- Chỉ một client nộp cho mỗi câu; không reset gì (Mock tự reset).
- --b-ssh dev@judge-node: máy B ở máy khác (không mount được share): chạy machine_b ở đó qua ssh (repo ~/BTL_TTUD),
  file qua experiments/lan/ssh_relay.py. --a-bin/--a-flags/--a-short và --b-bin/--b-flags/--b-short để thử biến thể.
"""
import argparse
from datetime import datetime
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from hexudon.live_api import LiveAPI, list_matches  # noqa: E402

OUT = ROOT / "results" / "mock_rounds"


def ranking(api, game_id):
    detail = api.request("GET", "/api/game/result", game_id=game_id, timeout=10)["detail"]
    rows = [(str(t), d) for t, d in detail.items() if d and d.get("days_submitted")]
    rows.sort(key=lambda r: (-r[1]["distinct_types"], -r[1]["cumulative_daily_types"],
                             -r[1]["total_servings"], r[1]["cumulative_response_time"]))
    return rows


def sources(log_path):
    """Số ngày máy A nộp bài của máy B (dòng 'bài máy B' trong log client)."""
    try:
        text = log_path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    return len(set(re.findall(r"Ngày (\d+):[^\n]*bài máy B", text)))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--match", type=int, default=14)
    parser.add_argument("--questions", nargs="*", help="Chỉ chơi các câu này (mặc định mọi câu)")
    parser.add_argument("--rounds", type=int, default=8, help="Số vòng rồi dừng (0 = chạy mãi)")
    parser.add_argument("--min-select", type=float, default=22.0)
    parser.add_argument("--a-threads", type=int, default=4)
    parser.add_argument("--b-threads", type=int, default=4, help="0 = chỉ máy A")
    parser.add_argument("--b-ssh", help="máy B ở xa, vd dev@judge-node (machine_b chạy ở đó, file qua ssh_relay)")
    parser.add_argument("--a-bin", default="")
    parser.add_argument("--a-flags", default="", help="--cpp-flags của máy A (rỗng = mặc định)")
    parser.add_argument("--a-short", type=float, default=0.0, help="--cpp-short-seconds của máy A")
    parser.add_argument("--b-bin", default="", help="--bin của machine_b (đường dẫn trên máy B)")
    parser.add_argument("--b-flags", default="", help="--flags của machine_b (nên giống --a-flags)")
    parser.add_argument("--b-short", type=float, default=0.0, help="--short-seconds của machine_b")
    parser.add_argument("--tag", default="", help="nhãn ghi vào rankings")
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

    say(f"== {datetime.now():%d/%m %H:%M:%S} bắt đầu (hai máy trên một PC), trận {args.match}, câu {list(questions)}, "
        f"A {args.a_threads} luồng, B {args.b_threads} luồng")
    rounds = 0
    while not args.rounds or rounds < args.rounds:
        ready = []
        for name, gid in questions.items():
            if played[name] > min(played.values()):
                continue
            try:
                state = api.request("GET", "/api/game/state", game_id=gid, timeout=10)
            except Exception:
                continue
            left = state.get("selection_deadline_in")
            if state.get("status") == "selecting_agents" and left is not None and left >= args.min_select:
                ready.append((played[name], name, gid))
        if not ready:
            time.sleep(3)
            continue
        _, name, gid = min(ready)
        stamp = datetime.now().strftime("%m%d_%H%M%S")
        run = OUT / f"{stamp}_{name}"
        started = time.time()
        say(f"-- {datetime.now():%H:%M:%S} vào {name}{' [' + args.tag + ']' if args.tag else ''}")
        peer, relay, runname = None, None, f"m2m_{stamp}_{name}"
        b_extra = ((["--bin", args.b_bin] if args.b_bin else []) + (["--flags", args.b_flags] if args.b_flags else [])
                   + (["--short-seconds", str(args.b_short)] if args.b_short else []))
        if args.b_threads and args.b_ssh:
            (run / "cpp").mkdir(parents=True, exist_ok=True)
            relay = subprocess.Popen([sys.executable, "-X", "utf8", str(ROOT / "experiments/lan/ssh_relay.py"), "local",
                                      str(run / "cpp"), args.b_ssh, f"live/{runname}/cpp"], cwd=ROOT,
                                     stdout=(run / "relay.log").open("w", encoding="utf-8"), stderr=subprocess.STDOUT)
            time.sleep(2)
            quoted = " ".join(f"'{x}'" if " " in x else x for x in b_extra)
            remote = (f"cd ~/BTL_TTUD && (PYTHONPATH=src nohup nice -n 5 python3 -X utf8 -m hexudon.machine_b {gid} "
                      f"--dest $HOME/live/{runname}/cpp --portfolio --threads {args.b_threads} "
                      f"--work results/machine_b_{runname} {quoted} > ~/mb_{runname}.log 2>&1 < /dev/null &)")
            subprocess.run(["ssh", "-o", "BatchMode=yes", args.b_ssh, remote], timeout=30, capture_output=True)
        elif args.b_threads:
            (run / "cpp").mkdir(parents=True, exist_ok=True)
            env = dict(os.environ, PYTHONPATH=str(ROOT / "src"))
            peer = subprocess.Popen([sys.executable, "-X", "utf8", "-m", "hexudon.machine_b", gid, "--dest", str(run / "cpp"),
                                     "--portfolio", "--threads", str(args.b_threads), "--work", str(run / "machine_b"),
                                     *b_extra],
                                    cwd=ROOT, env=env, stdout=(run / "machine_b.log").open("w", encoding="utf-8"),
                                    stderr=subprocess.STDOUT)
        client = OUT / f"{stamp}_{name}.log"
        with client.open("w", encoding="utf-8") as client_log:
            subprocess.run([sys.executable, "-X", "utf8", str(ROOT / "play_match.py"), gid, "--algorithm", "cpp",
                            "--mode", "timed", "--cpp-threads", str(args.a_threads), "--run-dir", str(run),
                            *(["--cpp-bin", args.a_bin] if args.a_bin else []),
                            *(["--cpp-flags", args.a_flags] if args.a_flags else []),
                            *(["--cpp-short-seconds", str(args.a_short)] if args.a_short else []),
                            *(["--peer-dir"] if args.b_threads else ["--single-machine"])],
                           cwd=ROOT, stdout=client_log, stderr=subprocess.STDOUT)
        if peer is not None:  # dừng cả cây tiến trình máy B (pair_study / day con có thể còn chạy)
            if os.name == "nt":
                subprocess.run(["taskkill", "/PID", str(peer.pid), "/T", "/F"], capture_output=True)
            else:
                peer.kill()
            peer.wait()
        if relay is not None:
            subprocess.run(["ssh", "-o", "BatchMode=yes", args.b_ssh, f"pkill -f '[h]exudon.machine_b {gid}'"],
                           timeout=30, capture_output=True)
            if os.name == "nt":
                subprocess.run(["taskkill", "/PID", str(relay.pid), "/T", "/F"], capture_output=True)
            else:
                relay.kill()
            relay.wait()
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
        b_days = sources(client) if args.b_threads else None
        say(f"   {name}: mình {score(mine) if mine else 'KHÔNG CÓ ĐIỂM'} "
            f"({mine['cumulative_response_time'] if mine else '-'} s), hạng {rank}/{len(rows)} đội có điểm"
            f"{'; trên mình: ' + above if above else ''}"
            f"{f'; bài máy B {b_days} ngày' if b_days is not None else ''} [{time.time() - started:.0f} s]")
        with (OUT / "rankings.jsonl").open("a", encoding="utf-8") as handle:
            handle.write(json.dumps({"time": stamp, "question": name, "game_id": gid, "me": me, "two_machine": bool(args.b_threads),
                                     "b": args.b_ssh or "local", "tag": args.tag,
                                     "rows": [{"team": t, "name": names.get(t, t), **d} for t, d in rows]},
                                    ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
