"""Máy B (máy phụ) khi thi: tính khung cặp ngày ngắn rồi gửi sang máy A. Chỉ gửi GET, không nộp bài.

python -X utf8 -m hexudon.machine_b <game_id> --dest "\\\\MAY-A\\hexudon\\results\\live\\<game>_<team>\\cpp"

1. Đọc config, đợi máy A chọn xe (đọc đội hình của đội mình từ /api/game/state).
2. `hexudon pairs` cho biết cặp ngày ngắn (a, b) và hạn chót (đầu ngày `deadline`).
3. Chạy pair_study với toàn bộ nhân tới sát hạn chót (trừ --margin giây), ghi file tạm.
4. Chép sang --dest/pair.txt (ghi .tmp rồi đổi tên); solver trên máy A nạp ở đầu ngày kế tiếp
   (cờ --pair-wait mà cpp_bridge luôn truyền). Khung "KHÔNG khả thi" thì không gửi.
Chỉ gửi cặp có hạn chót sớm nhất (solver nhận một khung).
"""

import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

from .cpp_bridge import ROOT, short_pairs, write_problem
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
    print("Đã tải config; đợi máy A chọn xe...", flush=True)
    while True:
        state = api.request("GET", "/api/game/state", game_id=args.game_id, timeout=10)
        kinds = own_kinds(state, api.team_id)
        if kinds:
            break
        time.sleep(args.poll)
    print("Đội hình:", kinds, flush=True)
    pairs = short_pairs(config, kinds, work, binary=args.bin)
    if not pairs:
        print("Không có cặp ngày ngắn cần khung; máy B rảnh.", flush=True)
        return
    # Cặp có hạn chót sớm nhất mà vẫn còn đủ thời gian (≥ 60 s) cho pair_study; cặp hạn quá sớm thì bỏ.
    state = api.request("GET", "/api/game/state", game_id=args.game_id, timeout=10)
    usable = [p for p in sorted(pairs, key=lambda p: p[2])
              if seconds_until_day(state, config, p[2]) - args.margin >= 60]
    if not usable:
        print(f"Các cặp {pairs} đều quá hạn cho pair_study; máy B rảnh.", flush=True)
        return
    a, b, deadline, patrols = usable[0]
    budget = min(args.max_seconds, seconds_until_day(state, config, deadline) - args.margin)
    print(f"Cặp ngày {a + 1}-{b + 1}, hạn chót đầu ngày {deadline + 1}, chạy pair_study {budget:.0f} s "
          f"với {args.threads} luồng.", flush=True)
    if budget < 20:
        print("Không đủ thời gian cho pair_study; bỏ qua (máy A dùng đặt trước đường tuần tự).", flush=True)
        return
    out = work / "pair.txt"
    if out.exists():
        out.unlink()
    env = dict(os.environ, THREADS=str(args.threads))
    proc = subprocess.run([str(Path(args.pair_bin).resolve()), str(work / "problem.txt"), str(patrols), str(a), str(b),
                           str(int(budget)), "1", str(out)], capture_output=True, text=True, env=env,
                          timeout=budget + 30)
    print(proc.stdout[-400:], flush=True)
    if not out.exists() or "KHÔNG" in proc.stdout:
        print("Khung không khả thi hoặc lỗi; không gửi.", flush=True)
        return
    dest = Path(args.dest)
    dest.mkdir(parents=True, exist_ok=True)
    tmp = dest / "pair.txt.tmp"
    shutil.copyfile(out, tmp)
    os.replace(tmp, dest / "pair.txt")
    print(f"Đã gửi khung sang {dest / 'pair.txt'}.", flush=True)


if __name__ == "__main__":
    sys.exit(main())
