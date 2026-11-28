"""Đo khoảng cách Q theo ngày so với một đội khác trên Mock: lập ngày d từ ĐÚNG trạng thái đầu ngày của đội đó.

python -X utf8 experiments/mapbench/team_gap.py --q Q06 --team 78 [--round -1] [--days 1-10] --budget 26 --threads 4 \
    [--bin cpp/hexudon.exe] [--flags "..."] --tag x

results/server_data/data/mock_days.jsonl có ảnh chụp sau mỗi ngày của từng đội (vị trí, xăng, đội hình, servings cộng dồn).
Mock báo players 58–59 nên tắc gần như không có -> trạng thái đầu ngày d của đội kia = vị trí/xăng cuối ngày d−1 của họ.
Với mỗi ngày: chạy `hexudon day` (CppSession như client) từ trạng thái đó, so Q của mình với Q ngày d của họ.
Mình ≥ họ ở mọi ngày -> họ hơn nhờ vị trí cuối ngày (liên ngày); mình < họ -> định tuyến trong ngày.
Kết quả: experiments/mapbench/results/gap_<tag>.json.
"""
import argparse
import json
from pathlib import Path
import shutil
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from hexudon.cpp_bridge import CppSession, DEFAULT_FLAGS, auto_of, prepare  # noqa: E402
from hexudon.model import Agent, Board, State  # noqa: E402
from hexudon.simulator import simulate_day  # noqa: E402

DATA = ROOT / "results/server_data/data"


def rounds_of(q, team):
    snaps = {}
    for line in open(DATA / "mock_days.jsonl", encoding="utf-8"):
        r = json.loads(line)
        if r["question"] != q or team not in r["teams"]:
            continue
        t = r["teams"][team]
        snaps.setdefault(int(r["starts_at"]), {})[t.get("days") or 0] = t
    return {st: s for st, s in sorted(snaps.items()) if all(d in s for d in range(1, 11))}


def config_of(q, starts):
    f = DATA / "configs" / f"{q}_{starts}.json"
    c = json.loads(f.read_text(encoding="utf-8-sig"))
    return c.get("config", c)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--q", required=True)
    p.add_argument("--team", default="78")
    p.add_argument("--round", type=int, default=-1, help="chỉ số lượt đủ 10 ngày của đội đó (-1 = mới nhất)")
    p.add_argument("--days", default="1-10")
    p.add_argument("--budget", type=float, default=26.0)
    p.add_argument("--threads", type=int, default=4)
    p.add_argument("--flags", default="")
    p.add_argument("--bin", default=str(ROOT / "cpp/hexudon.exe"))
    p.add_argument("--tag", required=True)
    a = p.parse_args()
    rs = rounds_of(a.q, a.team)
    st = list(rs)[a.round]
    snap = rs[st]
    cfg = config_of(a.q, st)
    players = cfg.get("players", 1) or 1
    board = Board.from_dict(dict(cfg, busyThreshold=cfg["busyThreshold"] * players,
                                 jammedThreshold=cfg["jammedThreshold"] * players))
    kinds = [0 if k == "patrol" else 1 for k in snap[1]["kinds"]]
    allb = {s.get("brand", s.get("type")) for s in cfg["spots"]}
    nbr = len(allb)
    lo, hi = map(int, a.days.split("-"))
    folder = ROOT / "experiments/mapbench/work" / f"gap_{a.tag}"
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    flags = a.flags.split() if a.flags else list(DEFAULT_FLAGS)
    prepare(cfg, kinds, folder, binary=a.bin, auto=auto_of(flags))
    rows = []
    print(f"{a.tag}: {a.q} đội {a.team} lượt {st} ({len(rs)} lượt đủ), đội hình {kinds}, tổng họ {snap[10]['servings']}", flush=True)
    for day in range(lo, hi + 1):
        if day == 1:
            state = State.initial(board, kinds)
        else:
            prev = snap[day - 1]
            agents = [Agent(k, pos, board.fuel_limit if f is None else f) for k, pos, f in zip(kinds, prev["cells"], prev["fuel"])]
            agents = [Agent(x.kind, x.pos, 0) if x.kind == 1 else x for x in agents]
            state = State(agents, day=day - 1, brands=set(allb) if prev.get("types") == nbr else set())
        theirs = snap[day]["servings"] - (snap[day - 1]["servings"] if day > 1 else 0)
        t0 = time.time()
        session = CppSession(cfg, board, state, a.budget, folder, binary=a.bin, threads=a.threads, flags=flags)
        actions = session.result()
        res = simulate_day(board, state, actions, board.day_steps[day - 1]) if actions else None
        q = (res.state.portions - state.portions) if res and res.valid else None
        rows.append({"day": day, "steps": board.day_steps[day - 1], "theirs": theirs, "ours": q, "secs": round(time.time() - t0, 1)})
        print(f"  ngày {day} (S={board.day_steps[day - 1]}): họ {theirs}, mình từ trạng thái họ {q} ({rows[-1]['secs']} s)", flush=True)
        (folder / "warm.txt").unlink(missing_ok=True)  # trạng thái hôm sau là của họ, không phải của mình
    tot_t = sum(r["theirs"] for r in rows); tot_o = sum(r["ours"] or 0 for r in rows)
    print(f"== {a.tag}: ngày {lo}-{hi} họ {tot_t}, mình {tot_o}, chênh {tot_o - tot_t}", flush=True)
    (ROOT / "experiments/mapbench/results" / f"gap_{a.tag}.json").write_text(
        json.dumps({"args": vars(a), "round": st, "kinds": kinds, "rows": rows}, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
