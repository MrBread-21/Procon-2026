"""Practice: chơi liên tục từng câu một máy, chơi xong reset ngay để không lộ điểm.

    python -X utf8 experiments/practice_loop.py [--match 28] [--questions Q1 Q3 ...] [--rounds N] [--threads 7]
        [--types Q1=0,0,0,0,1 ...]

- Mỗi lượt chọn câu chơi ít lần nhất, chạy `play_match.py --algorithm cpp --mode practice --single-machine`.
- `--types CÂU=K0,K1,...`: cố định đội hình xe cho câu đó (1 = xe tiếp tế) thay vì để bộ chọn xe tự chọn.
- Câu đang `in_progress` thì bỏ qua (có thể người khác đang chơi); câu `finished` thì reset trước khi chơi.
- Chơi xong đọc điểm trong log client, ghi results/practice_rounds/diem.txt, rồi reset câu đó.
  Reset lỗi (mạng) thì thử lại tới khi được; không reset được thì dừng hẳn để không chơi tiếp khi điểm đang hiện.
"""
import argparse
import ast
from datetime import datetime
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from hexudon.live_api import LiveAPI, list_matches  # noqa: E402

OUT = ROOT / "results" / "practice_rounds"
LIVE = ROOT / "results" / "live"
MARK = "Kết quả đội mình:"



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

def reset(api, gid, tries=20):
    for attempt in range(tries):
        try:
            return api.request("POST", "/api/game/practice/reset", body={"game_id": gid}, timeout=30)
        except Exception as error:
            print(f"   reset lỗi ({error}), thử lại", flush=True)
            time.sleep(min(60, 5 * (attempt + 1)))
    return None


def score_from_log(path):
    for line in reversed(path.read_text(encoding="utf-8", errors="replace").splitlines()):
        if MARK in line:
            try:
                d = ast.literal_eval(line.split(MARK, 1)[1].strip())
                return f"{d['distinct_types']}/{d['cumulative_daily_types']}/{d['total_servings']}"
            except (ValueError, SyntaxError, KeyError, TypeError):
                return line.strip()
    return None


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--match", type=int, default=28)
    parser.add_argument("--questions", nargs="*", help="Chỉ chơi các câu này (mặc định mọi câu)")
    parser.add_argument("--rounds", type=int, default=0, help="Số lượt rồi dừng (0 = chạy mãi)")
    parser.add_argument("--threads", type=int, default=8)
    parser.add_argument("--types", nargs="*", default=[], metavar="CÂU=K0,K1,...",
                        help="Cố định đội hình cho từng câu thay vì để bộ chọn xe tự chọn, vd Q1=0,0,0,0,1 (1 = xe tiếp tế)")
    parser.add_argument("--peer", action="store_true",
                        help="Hai máy: máy B chạy experiments/practice_loop_b.py trỏ vào thư mục chia sẻ results/live")
    args = parser.parse_args()
    api = LiveAPI(str(ROOT / ".env"))
    match = next(m for m in list_matches(api) if m["id"] == args.match)
    if not match.get("is_practice"):
        raise SystemExit(f"Trận {args.match} không phải Practice.")
    questions = {q["name"]: q["id"] for q in match["questions"]
                 if not args.questions or q["name"] in args.questions}
    played = {name: 0 for name in questions}
    fixed = {}
    for item in args.types:
        name, _, kinds = item.partition("=")
        fixed[name] = [k.strip() for k in kinds.split(",") if k.strip()]
        if name not in questions or not fixed[name] or set(fixed[name]) - {"0", "1"}:
            raise SystemExit(f"--types sai: {item}")
    OUT.mkdir(parents=True, exist_ok=True)
    log = (OUT / "diem.txt").open("a", encoding="utf-8")

    def say(text):
        print(text, flush=True)
        log.write(text + "\n")
        log.flush()

    say(f"== {datetime.now():%d/%m %H:%M:%S} bắt đầu, trận {args.match}, câu {list(questions)}, {args.threads} luồng"
        + (f", đội hình cố định {fixed}" if fixed else ""))
    rounds = 0
    while not args.rounds or rounds < args.rounds:
        name = min(played, key=played.get)
        gid = questions[name]
        try:
            status = api.request("GET", "/api/game/state", game_id=gid, timeout=15).get("status")
        except Exception as error:
            say(f"-- {name}: không đọc được trạng thái ({error}), chờ 30 s")
            time.sleep(30)
            continue
        if status in ("in_progress", "running", "playing"):
            say(f"-- {name}: đang có người chơi, bỏ qua")
            played[name] += 1
            time.sleep(5)
            continue
        if status == "finished" and reset(api, gid) is None:
            raise SystemExit(f"Không reset được {name}, dừng.")
        stamp = datetime.now().strftime("%m%d_%H%M%S")
        started = time.time()
        say(f"-- {datetime.now():%H:%M:%S} vào {name}")
        client_log = OUT / f"{stamp}_{name}.log"
        tag = f"loop_{stamp}_{name}"
        if args.peer:
            # máy B đọc file này qua thư mục chia sẻ để biết game_id và thư mục ghi bài của lượt mới
            run_dir, mode = LIVE / tag, ["--peer-dir"]
            LIVE.mkdir(parents=True, exist_ok=True)
            publish(LIVE / "loop_cur.txt", f"{tag} {gid}\n")
        else:
            run_dir, mode = OUT / f"{stamp}_{name}", ["--single-machine"]
        with client_log.open("w", encoding="utf-8") as handle:
            subprocess.run([sys.executable, "-X", "utf8", str(ROOT / "play_match.py"), gid, "--algorithm", "cpp",
                            "--mode", "practice", "--cpp-threads", str(args.threads), *mode,
                            "--practice-selection", "30",
                            *(["--types", *fixed[name]] if name in fixed else []),
                            "--run-dir", str(run_dir)],
                           cwd=ROOT, stdout=handle, stderr=subprocess.STDOUT)
        played[name] += 1
        rounds += 1
        score = score_from_log(client_log)
        if reset(api, gid) is None:
            say(f"   {name}: {score or 'KHÔNG CÓ ĐIỂM'}; KHÔNG reset được, dừng để không lộ điểm")
            raise SystemExit(1)
        say(f"   {name}: U/D/Q {score or 'KHÔNG CÓ ĐIỂM (xem log)'}, đã reset [{time.time() - started:.0f} s]")


if __name__ == "__main__":
    main()
