"""Máy B (máy phụ) khi thi: tính khung cặp ngày ngắn rồi gửi sang máy A. Chỉ gửi GET, không nộp bài.

python -X utf8 -m hexudon.machine_b <game_id> --dest "\\\\MAY-A\\hexudon\\results\\live\\<game>_<team>\\cpp"

1. Đọc config; `hexudon pairs` cho biết cặp ngày ngắn (a, b) và hạn chót (đầu ngày `deadline`). Cặp chỉ
   phụ thuộc daySteps, nên bắt đầu ngay với P = số xe - 1, không đợi máy A chọn xe (thêm ~30 s).
2. Theo dõi đội hình máy A chọn (/api/game/state); P thật khác thì dừng và tính lại khung.
3. Lần lượt từng cặp theo hạn chót: pair_study với toàn bộ nhân tới sát hạn chót (trừ --margin giây).
4. Chép sang --dest/pair_<a>_<b>.txt (ghi .tmp rồi đổi tên); client máy A truyền mọi file khung đã có
   qua --pair-wait ở mỗi lần gọi `day`. Khung "KHÔNG khả thi" hoặc cặp không còn 60 s thì bỏ.
"""

import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

from .cpp_bridge import ROOT, pair_name, short_pairs, write_problem
from .live_api import LiveAPI


def own_kinds(state, team):
    own = state.get("teams", {}).get(str(team), {})
    agents = own.get("agents") or []
    kinds = [a.get("kind") for a in agents if isinstance(a, dict)]
    return kinds if kinds and all(k in (0, 1) for k in kinds) and own.get("types_selected") else None


def seconds_until_day(state, config, day):
    """Ước số giây tới đầu ngày `day` (0-based) theo thời gian còn lại máy chủ báo."""
    current = state.get("day", -1)
    secs = config.get("daySeconds") or [30] * len(config["daySteps"])
    if current is None or current < 0:
        left = state.get("selection_deadline_in") or 0
        return left + sum(secs[:day])
    left = state.get("day_deadline_in") or 0
    return left + sum(secs[current + 1:day])


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("game_id")
    parser.add_argument("--dest", required=True, help="Thư mục cpp của máy A (đường dẫn mạng hoặc ổ chia sẻ)")
    parser.add_argument("--env", default=str(ROOT / ".env"))
    parser.add_argument("--base-url", default="https://hexudon.hairbui76.id.vn")
    parser.add_argument("--bin", default=str(ROOT / "cpp" / "hexudon.exe"))
    parser.add_argument("--pair-bin", default=str(ROOT / "cpp" / "pair_study.exe"))
    parser.add_argument("--threads", type=int, default=os.cpu_count() or 8)
    parser.add_argument("--margin", type=float, default=12.0, help="Giây chừa trước hạn chót để chép file")
    parser.add_argument("--max-seconds", type=float, default=300.0)
    parser.add_argument("--work", default=str(ROOT / "results" / "machine_b"))
    parser.add_argument("--poll", type=float, default=1.0)
    args = parser.parse_args()
    api = LiveAPI(args.env, args.base_url)
    work = Path(args.work)
    work.mkdir(parents=True, exist_ok=True)
    config = api.request("GET", "/api/game/config", game_id=args.game_id, timeout=10)
    write_problem(config, work)
    cars = len(config["agents"])
    # Có cặp ngày ngắn hay không chỉ phụ thuộc daySteps; đội hình chỉ quyết định số xe tuần tra P.
    # Bắt đầu ngay với đội hình giả 1 xe tiếp tế (P = số xe - 1, pick gần như luôn chọn vậy), không đợi A
    # chọn xe: thêm ~30 s cho pair_study. Khi biết đội hình thật mà P khác thì chạy lại với P đúng.
    guess = [1] + [0] * (cars - 1) if cars > 1 else [0]
    pairs = short_pairs(config, guess, work, binary=args.bin)
    if not pairs:
        print("Không có cặp ngày ngắn cần khung; máy B rảnh.", flush=True)
        return
    print(f"Cặp ngày ngắn: {[(a + 1, b + 1) for a, b, _, _ in pairs]}; bắt đầu ngay với P = {cars - 1}.", flush=True)
    dest = Path(args.dest)
    dest.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, THREADS=str(args.threads))
    kinds = None

    def actual_patrols():
        nonlocal kinds
        if kinds is None:
            try:
                kinds = own_kinds(api.request("GET", "/api/game/state", game_id=args.game_id, timeout=10), api.team_id)
            except Exception:  # mạng chập chờn: thử lại lần sau
                return None
            if kinds:
                print("Đội hình máy A đã chọn:", kinds, flush=True)
        return kinds.count(0) if kinds else None

    # Lần lượt từng cặp theo hạn chót; mỗi cặp dùng thời gian tới sát hạn của nó (tính lại sau cặp trước).
    # Cặp không còn ≥ 60 s thì bỏ (máy A tự đặt trước đường tuần tự cho cặp đó).
    for a, b, deadline, patrols in sorted(pairs, key=lambda p: p[2]):
        patrols = actual_patrols() or patrols
        name = pair_name(a, b)
        out = work / name
        while True:
            state = api.request("GET", "/api/game/state", game_id=args.game_id, timeout=10)
            budget = min(args.max_seconds, seconds_until_day(state, config, deadline) - args.margin)
            if budget < 60:
                print(f"Cặp ngày {a + 1}-{b + 1}: chỉ còn {budget:.0f} s trước hạn chót đầu ngày {deadline + 1}; "
                      "bỏ qua.", flush=True)
                break
            print(f"Cặp ngày {a + 1}-{b + 1}, hạn chót đầu ngày {deadline + 1}: pair_study P={patrols}, "
                  f"{budget:.0f} s, {args.threads} luồng.", flush=True)
            if out.exists():
                out.unlink()
            log_path = work / (name + ".log")
            log = open(log_path, "w", encoding="utf-8")
            proc = subprocess.Popen([str(Path(args.pair_bin).resolve()), str(work / "problem.txt"), str(patrols),
                                     str(a), str(b), str(int(budget)), "1", str(out)],
                                    stdout=log, stderr=subprocess.STDOUT, env=env)
            restart = False
            while proc.poll() is None:
                time.sleep(2)
                real = actual_patrols()
                if real is not None and real != patrols:
                    print(f"Máy A chọn {real} xe tuần tra (không phải {patrols}); tính lại khung.", flush=True)
                    proc.kill()
                    proc.wait()
                    patrols, restart = real, True
                    break
            log.close()
            if restart:
                continue
            output = log_path.read_text(encoding="utf-8", errors="replace")
            print(output[-300:], flush=True)
            if not out.exists() or "KHÔNG" in output:
                print(f"Cặp ngày {a + 1}-{b + 1}: khung không khả thi hoặc lỗi; không gửi.", flush=True)
                break
            tmp = dest / (name + ".tmp")
            shutil.copyfile(out, tmp)
            os.replace(tmp, dest / name)
            print(f"Đã gửi khung sang {dest / name}.", flush=True)
            break


if __name__ == "__main__":
    sys.exit(main())
