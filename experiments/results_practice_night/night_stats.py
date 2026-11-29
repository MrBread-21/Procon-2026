"""Thống kê các lượt Practice LAN (results/live/lanC_<glob>_Q*): điểm cuối, D/Q theo ngày (bài đã nộp), đội hình,
số ngày bài máy B. python -X utf8 night_stats.py [glob ...]   (mặc định 1129_*)"""
import glob, re, statistics as st, sys, json
from collections import defaultdict
from pathlib import Path

ROOT = Path(r"F:/Research/Procon2026/BTL_TTUD")
pats = sys.argv[1:] or ["1129_*"]
runs = []
for pat in pats:
    for d in sorted(glob.glob(str(ROOT / "results/live" / f"lanC_{pat}_Q*"))):
        d = Path(d)
        log = (d / "machine_a.log")
        if not log.exists():
            continue
        text = log.read_text(encoding="utf-8", errors="replace")
        m = re.search(r"distinct_types': (\d+), 'cumulative_daily_types': (\d+), 'total_servings': (\d+)", text)
        if not m:
            continue
        kinds = re.search(r"Vai trò đã chọn \(0 tuần tra, 1 tiếp tế\): \[([^\]]*)\]", text)
        bdays = {int(x) for x in re.findall(r"Ngày (\d+): tạo output.*bài máy B", text)}
        days = []
        for i in range(1, 11):
            if i in bdays:
                f = d / "cpp" / f"day_{i:02d}_seedB.txt"
                line = next((l for l in f.read_text(encoding="utf-8").splitlines() if l.startswith("score ")), "score 0 0")
            else:
                f = d / "cpp" / f"cpp_{i:02d}.log"
                ls = [l for l in f.read_text(encoding="utf-8", errors="replace").splitlines() if l.startswith("ok ")] if f.exists() else []
                line = ls[-1] if ls else "ok 0 0"
            p = line.split()
            days.append((int(p[1]), int(p[2])))
        nb = len(list((d / "cpp").glob("day_*_seedB.txt")))
        runs.append(dict(run=d.name, q=d.name.split("_")[-1], U=int(m[1]), D=int(m[2]), Q=int(m[3]),
                         kinds=kinds[1].replace(" ", "") if kinds else "?", bdays=sorted(bdays), nb=nb, days=days))

by = defaultdict(list)
for r in runs:
    by[r["q"]].append(r)
for q in sorted(by):
    rs = by[q]
    D = [r["D"] for r in rs]; Q = [r["Q"] for r in rs]
    sd = lambda v: st.pstdev(v) if len(v) > 1 else 0
    print(f"== {q}: {len(rs)} lượt | D TB {st.mean(D):.2f} (min {min(D)} max {max(D)}) | Q TB {st.mean(Q):.1f} "
          f"sd {sd(Q):.1f} (min {min(Q)} max {max(Q)}) | B gửi {[r['nb'] for r in rs]} | bài B {sum(len(r['bdays']) for r in rs)} ngày")
    for i in range(10):
        dd = [r["days"][i][0] for r in rs]; qq = [r["days"][i][1] for r in rs]
        print(f"   ngày {i+1:2d}: D TB {st.mean(dd):5.2f} [{min(dd)}-{max(dd)}]  Q TB {st.mean(qq):5.1f} sd {sd(qq):4.1f} [{min(qq)}-{max(qq)}]")
    kk = defaultdict(list)
    for r in rs:
        kk[r["kinds"]].append((r["D"], r["Q"]))
    for k, v in sorted(kk.items(), key=lambda kv: -st.mean(x[1] for x in kv[1])):
        print(f"   đội hình {k}: {len(v)} lượt, D TB {st.mean(x[0] for x in v):.1f}, Q TB {st.mean(x[1] for x in v):.1f} {sorted(x[1] for x in v)}")
    for r in rs:
        print(f"   {r['run']}: {r['U']}/{r['D']}/{r['Q']} kinds {r['kinds']} B {r['bdays']}")
json.dump(runs, open(Path(__file__).with_name("night_stats.json"), "w"), ensure_ascii=False)
