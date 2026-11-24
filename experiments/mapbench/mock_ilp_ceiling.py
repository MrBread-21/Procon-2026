"""Trần CP-SAT (ilp_bound.match_bound) cho 8 map Mock với đúng đội hình final22; ghi mock_ilp.json."""
import json, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from hexudon.ilp_bound import match_bound
from hexudon.model import Board
known = {r["map"]: r["kinds"] for r in json.loads((ROOT / "experiments/mapbench/results/final22.json").read_text(encoding="utf-8"))}
out = ROOT / "experiments/mapbench/results/mock_ilp_ceiling.json"
res = json.loads(out.read_text(encoding="utf-8")) if out.exists() else {}
names = sys.argv[1:] or ["real_old_M_Q01", "real_old_M_Q02", "real_old_M_Q03", "real_old_M_Q04",
                         "real_old_M_Q05", "real_old_M_Q06", "real_old_M_Q11", "real_old_M_Q18"]
for name in names:
    if name in res:
        continue
    c = json.loads((ROOT / f"experiments/mapbench/maps/{name}.json").read_text(encoding="utf-8-sig"))
    pl = c.get("players", 1) or 1
    board = Board.from_dict(dict(c, busyThreshold=c["busyThreshold"] * pl, jammedThreshold=c["jammedThreshold"] * pl))
    t = time.time()
    bound, daily = match_bound(board, known[name], 30.0, 3)
    res[name] = {"kinds": known[name], "bound": list(bound), "daily": daily}
    out.write_text(json.dumps(res, indent=1), encoding="utf-8")
    print(name, bound, round(time.time() - t), "s", flush=True)
