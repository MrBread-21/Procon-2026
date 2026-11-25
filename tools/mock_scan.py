#!/usr/bin/env python3
"""HEXUDON Mock: thu kết quả các đội chơi Mock Contest. Một file, chỉ dùng thư viện chuẩn, chỉ gửi GET.

Chép riêng file này lên bất kỳ máy nào có Python >= 3.8, không cần repo, rồi chạy:

    HEXUDON_TOKEN=... python3 mock_scan.py                # hoặc đặt token trong file .env cạnh script
    python3 mock_scan.py --out ./mock_data --match 14     # thư mục ghi, mã trận (mặc định 14 = Mock Contest)
    python3 mock_scan.py --summary --out ./mock_data      # in bảng tổng kết từ dữ liệu đã thu

Ghi vào --out:
  rounds.jsonl  mỗi vòng kết thúc: bảng điểm mọi đội có nộp bài (U, D, Q, thời gian phản hồi, số ngày nộp,
                xăng còn lại từng xe, chỉ số xe tiếp tế = xe không có xăng)
  days.jsonl    sau mỗi ngày: tổng suất, số loại, xăng của mọi đội đã nộp bài
  rounds.txt    mỗi vòng một dòng dễ đọc, kèm dòng "!!" khi token hết hạn / mạng lỗi
Token hết hạn: script không dừng, cứ 5 phút đọc lại token (biến môi trường hoặc .env); thay token là chạy tiếp.
"""
import argparse
import base64
from collections import defaultdict
from datetime import datetime
import json
import os
from pathlib import Path
import time
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

BASE = "https://hexudon.hairbui76.id.vn"
HERE = Path(__file__).resolve().parent


class APIError(Exception):
    def __init__(self, status, detail):
        self.status = status
        super().__init__(f"HTTP {status}: {detail}")


def read_token(env_file):
    token = os.environ.get("HEXUDON_TOKEN")
    if not token and Path(env_file).exists():
        for line in Path(env_file).read_text(encoding="utf-8-sig").splitlines():
            if line.strip().startswith("HEXUDON_TOKEN="):
                token = line.split("=", 1)[1].strip().strip('"').strip("'")
    if not token:
        raise APIError(401, f"thiếu HEXUDON_TOKEN (biến môi trường hoặc {env_file})")
    try:
        part = token.split(".")[1]
        expires = json.loads(base64.urlsafe_b64decode(part + "=" * (-len(part) % 4))).get("exp")
    except (ValueError, IndexError):
        expires = None
    return token, expires


def get(token, url, bearer=True, timeout=10):
    headers = {"Authorization": ("Bearer " if bearer else "") + token, "Accept": "application/json",
               "User-Agent": "hexudon-mock-scan"}
    try:
        with urlopen(Request(url, headers=headers), timeout=timeout) as response:
            return json.load(response)
    except HTTPError as error:
        raise APIError(error.code, error.read().decode("utf-8", "replace")[:200].replace(token, "[TOKEN]")) from None


def game(token, endpoint, game_id):
    return get(token, f"{BASE}{endpoint}?{urlencode({'game_id': game_id})}")


def manager(token, endpoint, params=None):
    return get(token, f"{BASE}/manager/api{endpoint}" + (f"?{urlencode(params)}" if params else ""), bearer=False)


def scan(args):
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    def log(text, warn=False):
        line = f"{'!! ' if warn else ''}{datetime.now():%d/%m %H:%M:%S} {text}"
        print(line, flush=True)
        with (out / "rounds.txt").open("a", encoding="utf-8") as handle:
            handle.write(line + "\n")

    def append(name, row):
        with (out / name).open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")

    def connect():
        while True:
            try:
                token, expires = read_token(args.env)
                if expires and expires < time.time():
                    raise APIError(401, "token đã hết hạn")
                match = next(m for m in manager(token, "/match")["data"] if m["id"] == args.match)
                questions = manager(token, "/question", {"match[eq_id]": args.match})["data"]
                left = f", token còn {(expires - time.time()) / 3600:.1f} giờ" if expires else ""
                log(f"kết nối trận {args.match} ({match.get('name')}), {len(questions)} câu{left}")
                names = {str(t["id"]): t["name"] for t in match.get("teams", [])}
                return token, expires, names, {q["name"]: q["id"] for q in questions}
            except (APIError, OSError, StopIteration, KeyError) as error:
                log(f"chưa kết nối được ({error}); thử lại sau 5 phút, thay token nếu đã hết hạn", warn=True)
                time.sleep(300)

    token, expires, names, questions = connect()
    last_status, last_day, warned = {}, {}, 0.0
    while True:
        if expires and expires - time.time() < 1800 and time.time() - warned > 600:
            log(f"token còn {(expires - time.time()) / 60:.0f} phút, hãy thay token", warn=True)
            warned = time.time()
        for qname, gid in questions.items():
            try:
                state = game(token, "/api/game/state", gid)
            except APIError as error:
                if error.status in (401, 403):
                    log(f"máy chủ từ chối token ({error.status})", warn=True)
                    token, expires, names, questions = connect()
                    break
                continue
            except OSError:
                continue
            status, day, teams = state.get("status"), state.get("day"), state.get("teams", {})
            stamp = datetime.now().strftime("%d/%m %H:%M:%S")
            played = {t: v for t, v in teams.items() if v.get("days_submitted")}
            if status in ("in_progress", "finished") and day and day >= 1 and last_day.get(qname) != day:
                if played:
                    append("days.jsonl", {"time": stamp, "question": qname, "day": day, "status": status,
                                          "teams": {t: {"name": names.get(t, t), "days": v.get("days_submitted"),
                                                        "servings": v.get("total_servings"),
                                                        "types": len(v.get("distinct_types") or []),
                                                        "fuel": [a.get("fuel") for a in v.get("agents", [])]}
                                                    for t, v in played.items()}})
                last_day[qname] = day
            if status == "selecting_agents":
                last_day[qname] = None
            if status == "finished" and last_status.get(qname) != "finished" and played:
                try:
                    detail = game(token, "/api/game/result", gid).get("detail", {})
                except (APIError, OSError):
                    detail = {}
                rows = []
                for t, d in detail.items():
                    if not d or not d.get("days_submitted"):
                        continue
                    agents = teams.get(str(t), {}).get("agents", [])
                    rows.append({"team": str(t), "name": names.get(str(t), str(t)), **d,
                                 "fuel_left": [a.get("fuel") for a in agents],
                                 "supply": [i for i, a in enumerate(agents) if a.get("fuel") is None]})
                rows.sort(key=lambda r: (-r["distinct_types"], -r["cumulative_daily_types"],
                                         -r["total_servings"], r["cumulative_response_time"]))
                if rows:
                    append("rounds.jsonl", {"time": stamp, "question": qname, "game_id": gid, "rows": rows})
                    log(f"{qname}: " + " | ".join(
                        f"{i}. {r['name']} {r['distinct_types']}/{r['cumulative_daily_types']}/{r['total_servings']}"
                        f" {r['cumulative_response_time']:.0f}s tiếp tế {r['supply']}" for i, r in enumerate(rows, 1)))
            last_status[qname] = status
        time.sleep(args.every)


def summary(args):
    path = Path(args.out) / "rounds.jsonl"
    if not path.exists():
        print(f"chưa có {path}")
        return
    seen, data = set(), defaultdict(lambda: defaultdict(list))
    for line in path.read_text(encoding="utf-8").splitlines():
        r = json.loads(line)
        for x in r["rows"]:
            key = (r["question"], x["team"], r["time"])
            if key not in seen:
                seen.add(key)
                data[r["question"]][x["name"]].append(x)
    for q in sorted(data):
        print(f"== {q}")
        for name, xs in sorted(data[q].items(), key=lambda kv: -max(x["total_servings"] for x in kv[1])):
            full = [x for x in xs if x["days_submitted"] >= max(y["days_submitted"] for y in xs)]
            qs = sorted(x["total_servings"] for x in full) or [0]
            ds = sorted(x["cumulative_daily_types"] for x in full) or [0]
            rt = sorted(x["cumulative_response_time"] for x in full) or [0]
            print(f"  {name:16s} {len(xs):3d} vòng | D {ds[0]}–{ds[-1]} | Q {qs[0]}–{qs[-1]} (trung vị {qs[len(qs) // 2]})"
                  f" | phản hồi {rt[0]:.0f}–{rt[-1]:.0f} s")


def main():
    parser = argparse.ArgumentParser(description="Thu kết quả các đội chơi Mock Contest HEXUDON (chỉ GET).")
    parser.add_argument("--match", type=int, default=14, help="Mã trận (mặc định 14 = Mock Contest)")
    parser.add_argument("--out", default=str(HERE / "mock_data"))
    parser.add_argument("--env", default=str(HERE / ".env"))
    parser.add_argument("--every", type=float, default=8.0, help="Giây giữa hai lượt hỏi (không nên < 5)")
    parser.add_argument("--summary", action="store_true", help="Chỉ in tổng kết từ dữ liệu đã thu")
    args = parser.parse_args()
    summary(args) if args.summary else scan(args)


if __name__ == "__main__":
    main()
