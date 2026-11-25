"""Mock Contest: thu kết quả mọi vòng của mọi câu (kể cả vòng mình không chơi) để biết các đội khác.

    python -X utf8 experiments/mock_harvest.py [--match 14] [--every 8] [--env .env] [--out DIR]

Chạy được trên máy khác (home server, Linux/Windows): chỉ cần Python >= 3.10, thư mục src/ và file .env có
HEXUDON_TOKEN (hoặc biến môi trường HEXUDON_TOKEN). Không cần C++, không nộp bài. Token hết hạn hoặc mạng lỗi
thì in cảnh báo vào harvest.txt và thử lại, đọc lại .env mỗi lần nên chỉ cần thay token, không cần khởi động lại.

Chỉ gửi GET. Mỗi --every giây đọc trạng thái mọi câu; câu nào sang 'finished' thì đọc ngay /api/game/result
và trạng thái từng đội (số ngày nộp, xăng còn lại, xe tiếp tế = xe không có xăng) trước khi câu tự reset.
Ghi results/mock_rounds/harvest.jsonl (đầy đủ), harvest.txt (một dòng mỗi vòng có đội nộp bài) và
harvest_days.jsonl (tổng suất/loại/xăng mỗi đội sau từng ngày),
kèm % Q so với cận trên của đội hình 1 xe tiếp tế tốt nhất (cận chỉ là mốc so sánh, không ai vượt được).
"""
import argparse
from datetime import datetime
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from hexudon.live_api import APIError, LiveAPI, list_matches  # noqa: E402
from hexudon.map_analysis import bounds_by_supply  # noqa: E402
from hexudon.model import Board  # noqa: E402

OUT = ROOT / "results" / "mock_rounds"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--match", type=int, default=14)
    parser.add_argument("--every", type=float, default=8.0)
    parser.add_argument("--env", default=str(ROOT / ".env"))
    parser.add_argument("--out", help="Thư mục ghi kết quả (mặc định results/mock_rounds)")
    args = parser.parse_args()
    global OUT
    if args.out:
        OUT = Path(args.out)
    OUT.mkdir(parents=True, exist_ok=True)

    def warn(text):
        line = f"!! {datetime.now():%d/%m %H:%M:%S} {text}"
        print(line, flush=True)
        with (OUT / "harvest.txt").open("a", encoding="utf-8") as handle:
            handle.write(line + "\n")

    def connect():
        """Đọc lại .env và danh sách trận tới khi được (token mới, mạng có lại)."""
        while True:
            try:
                api = LiveAPI(args.env)
                if api.expires_at and api.expires_at < time.time():
                    raise APIError(401, "token đã hết hạn")
                match = next(m for m in list_matches(api) if m["id"] == args.match)
                if api.expires_at:
                    print(f"token còn {(api.expires_at - time.time()) / 3600:.1f} giờ", flush=True)
                return api, match
            except Exception as error:
                warn(f"chưa kết nối được ({type(error).__name__}: {str(error)[:120]}); thử lại sau 5 phút. "
                     f"Token hết hạn thì thay HEXUDON_TOKEN trong {args.env}.")
                time.sleep(300)

    api, match = connect()
    names = {str(t["id"]): t["name"] for t in match["teams"]}
    me = str(api.team_id)
    questions = {q["name"]: q["id"] for q in match["questions"]}
    bounds = {}
    last = {name: None for name in questions}
    seen_day = {}
    failures, beat = 0, time.time()
    text = (OUT / "harvest.txt").open("a", encoding="utf-8")
    text.write(f"== {datetime.now():%d/%m %H:%M:%S} bắt đầu thu, trận {args.match}\n")
    text.flush()
    while True:
        if api.expires_at and api.expires_at - time.time() < 1800 and time.time() - beat > 600:
            warn(f"token còn {(api.expires_at - time.time()) / 60:.0f} phút; thay HEXUDON_TOKEN trong {args.env}.")
            beat = time.time()
        for name, gid in questions.items():
            try:
                state = api.request("GET", "/api/game/state", game_id=gid, timeout=10)
                failures = 0
            except APIError as error:
                if error.status in (401, 403):
                    warn(f"máy chủ từ chối token ({error.status}); chờ token mới.")
                    api, match = connect()
                    break
                failures += 1
                continue
            except Exception:
                failures += 1
                if failures == 40:
                    warn("mạng/máy chủ lỗi liên tục (40 lần); vẫn tiếp tục thử.")
                continue
            status = state.get("status")
            # Mỗi lần máy chủ sang ngày mới: chụp tổng suất, số loại và xăng của mọi đội đã nộp bài,
            # để so từng ngày (đội nào hơn ở ngày ngắn/dài, đầu/cuối trận).
            day = state.get("day")
            if status in ("in_progress", "finished") and day is not None and day >= 1 and seen_day.get(name) != day:
                snap = {str(t): {"days_submitted": v.get("days_submitted"), "servings": v.get("total_servings"),
                                 "types": len(v.get("distinct_types") or []),
                                 "fuel": [a.get("fuel") for a in v.get("agents", [])],
                                 "cells": [a.get("cell") for a in v.get("agents", [])],
                                 "kinds": [a.get("type") for a in v.get("agents", [])]}
                        for t, v in state.get("teams", {}).items() if v.get("days_submitted")}
                if snap:
                    with (OUT / "harvest_days.jsonl").open("a", encoding="utf-8") as handle:
                        handle.write(json.dumps({"time": datetime.now().strftime("%d/%m %H:%M:%S"),
                                                 "question": name, "day": day, "status": status,
                                                 "teams": snap}, ensure_ascii=False) + "\n")
                seen_day[name] = day
            if status == "selecting_agents":
                seen_day[name] = None
            if status == "finished" and last[name] != "finished":
                try:
                    detail = api.request("GET", "/api/game/result", game_id=gid, timeout=10)["detail"]
                except Exception:
                    detail = {}
                teams = state.get("teams", {})
                rows = []
                for team, d in detail.items():
                    if not d or not d.get("days_submitted"):
                        continue
                    agents = teams.get(str(team), {}).get("agents", [])
                    rows.append({"team": str(team), "name": names.get(str(team), str(team)), **d,
                                 "fuel_left": [a.get("fuel") for a in agents],
                                 "cells": [a.get("cell") for a in agents], "kinds": [a.get("type") for a in agents],
                                 "supply": [i for i, a in enumerate(agents) if a.get("fuel") is None]})
                rows.sort(key=lambda r: (-r["distinct_types"], -r["cumulative_daily_types"],
                                         -r["total_servings"], r["cumulative_response_time"]))
                stamp = datetime.now().strftime("%d/%m %H:%M:%S")
                if rows:
                    if name not in bounds:
                        try:
                            board = Board.from_dict(api.request("GET", "/api/game/config", game_id=gid, timeout=10))
                            bounds[name] = bounds_by_supply(board).get(1, (None, None, None))[0]
                        except Exception:
                            bounds[name] = None
                    bound = bounds[name]
                    with (OUT / "harvest.jsonl").open("a", encoding="utf-8") as handle:
                        handle.write(json.dumps({"time": stamp, "question": name, "game_id": gid, "me": me,
                                                 "bound_1supply": bound, "rows": rows}, ensure_ascii=False) + "\n")
                    parts = []
                    for i, r in enumerate(rows, 1):
                        q = r["total_servings"]
                        pct = f" {100 * q / bound[2]:.1f}%" if bound and bound[2] else ""
                        parts.append(f"{i}. {r['name']}{' (mình)' if r['team'] == me else ''} "
                                     f"{r['distinct_types']}/{r['cumulative_daily_types']}/{q}{pct} "
                                     f"{r['cumulative_response_time']:.0f}s tiếp tế {r['supply']}")
                    text.write(f"{stamp} {name}: " + " | ".join(parts) + "\n")
                    text.flush()
                    print(f"{stamp} {name}: {len(rows)} đội; " + " | ".join(parts[:4]), flush=True)
            last[name] = status
        time.sleep(args.every)


if __name__ == "__main__":
    main()
