"""Máy B cho practice_loop.py --peer và mock_loop.py --peer: mỗi lượt máy A mở thì chạy machine_b cho lượt đó.

    python -X utf8 experiments/practice_loop_b.py --share "\\\\192.168.50.1\\live" [--threads 16]
    python3 -X utf8 experiments/practice_loop_b.py --share /mnt/live

Đọc <share>/loop_cur.txt (máy A ghi "<thư mục> <game_id>"), thấy lượt mới thì chạy
`hexudon.machine_b <game_id> --dest <share>/<thư mục>/cpp --portfolio --practice --practice-pairs`.
Máy B không nộp bài.
"""
import argparse
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--share", required=True, help="Thư mục chia sẻ results/live của máy A")
    parser.add_argument("--threads", type=int, default=os.cpu_count() or 8)
    args = parser.parse_args()
    share = Path(args.share)
    env = dict(os.environ, PYTHONPATH=str(ROOT / "src"))
    last = None
    try:
        last = (share / "loop_cur.txt").read_text(encoding="utf-8").split()[0]
        print(f"Bỏ qua lượt cũ {last}, chờ lượt mới của máy A", flush=True)
    except (OSError, IndexError):
        print("Chờ máy A mở lượt đầu", flush=True)
    while True:
        try:
            fields = (share / "loop_cur.txt").read_text(encoding="utf-8").split()
            tag, gid = fields[:2]
            timed = fields[2:3] == ["timed"]
        except (OSError, ValueError):
            time.sleep(2)
            continue
        if tag == last:
            time.sleep(2)
            continue
        last = tag
        print(f"-- {time.strftime('%H:%M:%S')} lượt {tag}", flush=True)
        proc = subprocess.Popen([sys.executable, "-X", "utf8", "-m", "hexudon.machine_b", gid,
                                 "--dest", str(share / tag / "cpp"), "--portfolio",
                                 *([] if timed else ["--practice", "--practice-pairs", "--practice-lead", "30"]),
                                 "--threads", str(args.threads)], cwd=ROOT, env=env)
        # máy A reset ngay sau lượt nên machine_b có thể không thấy trạng thái finished: lượt mới mở thì dừng nó
        while proc.poll() is None:
            time.sleep(2)
            try:
                if (share / "loop_cur.txt").read_text(encoding="utf-8").split()[0] != tag:
                    proc.terminate()
                    proc.wait(30)
            except (OSError, IndexError):
                pass


if __name__ == "__main__":
    main()
