"""Đo lợi ích của khung cặp ngày ngắn (máy B): pair_study rồi solve HARD có --pair.

python -X utf8 experiments/mapbench/run_pair_bench.py --pair-seconds 150 --day-ms 8000 --tag pair_8s
Đội hình lấy từ một bench trước (--kinds-from). Cặp ngày: cặp có hạn chót muộn nhất còn khả thi
(hạn chót >= 2 ngày), vì cặp có hạn ở ngày 1 không đủ thời gian cho máy B khi thi.
"""
import argparse, json, os, subprocess, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src")); sys.path.insert(0, str(ROOT / "experiments/mapbench"))
from hexudon.cpp_bridge import short_pairs, write_problem  # noqa: E402
from run_bench import BEAM, load_plan, py_board, replay  # noqa: E402

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--bin", default=str(ROOT / "cpp/hexudon.exe"))
    p.add_argument("--pair-bin", default=str(ROOT / "cpp/pair_study.exe"))
    p.add_argument("--maps", default="experiments/mapbench/loss_maps/*.json")
    p.add_argument("--kinds-from", default="experiments/mapbench/results/loss_8s.json")
    p.add_argument("--pair-seconds", type=int, default=150)
    p.add_argument("--day-ms", type=int, default=8000)
    p.add_argument("--threads", type=int, default=4)
    p.add_argument("--tag", default="pair_8s")
    a = p.parse_args()
    kinds_of = {r["map"]: r["kinds"] for r in json.loads(Path(a.kinds_from).read_text(encoding="utf-8"))}
    out = ROOT / "experiments/mapbench/results" / f"{a.tag}.json"
    rows = []
    for path in sorted(ROOT.glob(a.maps)):
        name = path.stem
        cfg = json.loads(path.read_text(encoding="utf-8-sig")); kinds = kinds_of[name]
        work = ROOT / "experiments/mapbench/work" / a.tag / name
        problem = write_problem(cfg, work)
        pairs = [x for x in short_pairs(cfg, kinds, work, binary=a.bin) if x[2] >= 2]
        if not pairs:
            print(f"{name:16} không có cặp ngày ngắn khả thi", flush=True); continue
        pa, pb, deadline, patrols = max(pairs, key=lambda x: x[2])
        secs = a.pair_seconds if deadline >= 4 else min(a.pair_seconds, 100)
        frame = work / "pair.txt"
        t = time.time()
        proc = subprocess.run([str(Path(a.pair_bin).resolve()), str(problem), str(patrols), str(pa), str(pb), str(secs), "1", str(frame)],
                              capture_output=True, text=True, env=dict(os.environ, THREADS=str(a.threads)), timeout=secs + 60)
        feasible = "KHÔNG" not in proc.stdout and frame.exists()
        plan = work / "plan.txt"
        cmd = [str(Path(a.bin).resolve()), "solve", str(problem), str(plan), "--kinds", ",".join(map(str, kinds)),
               "--threads", str(a.threads), "--day-ms", str(a.day_ms), "--seed", "1", "--reserve", "1", *BEAM]
        if feasible:
            cmd += ["--pair", str(frame)]
        subprocess.run(cmd, capture_output=True, text=True, timeout=len(cfg["daySteps"]) * a.day_ms / 1000 * 3 + 120)
        score, daily, err = replay(py_board(cfg), *load_plan(plan)) if plan.exists() else (None, [], "không có plan")
        row = {"map": name, "pair": [pa, pb, deadline], "pair_secs": secs, "feasible": feasible,
               "pair_out": proc.stdout.strip().splitlines()[-1:] , "score": score, "daily": daily, "error": err,
               "secs": round(time.time() - t, 1)}
        rows.append(row); out.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"{name:16} cặp {pa+1}-{pb+1} ({secs}s, {'khả thi' if feasible else 'KHÔNG khả thi'}) | hard+pair {score} D/ngày {daily}", flush=True)

if __name__ == "__main__":
    main()
