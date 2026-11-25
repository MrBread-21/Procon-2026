"""So biến thể cờ day trên các map khó, cùng đội hình và cùng khung cặp ngày, nhiều seed (trung bình, không chọn seed).

python -X utf8 experiments/mapbench/hardfar_bench.py --maps real_m28_q4,real_m28_q3,gen_p28_0,gen_p28_1 \
    --variant base= --variant hf2="--hard-far 2" --seeds 1,2,3 --bin cpp/hexudon_hf.exe --tag hf

Bước 1 (một lần mỗi map): tính khung cặp ngày bằng pair_study (--pair-seconds, --threads) vào work/<tag>/frames/<map>.
Bước 2: mỗi (biến thể, seed, map) chơi cả trận qua run_day_bench.play với khung đó; --jobs lượt chạy song song.
Kết quả: results/<tag>.json (một dòng mỗi lượt) và bảng trung bình D/Q theo biến thể.
"""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import shlex
import shutil
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from hexudon.cpp_bridge import DEFAULT_FLAGS, prepare  # noqa: E402
from run_day_bench import frames, play  # noqa: E402

BENCH = ROOT / "experiments/mapbench"
KINDS = {"real_m28_q4": [0, 0, 0, 0, 1], "real_m28_q3": [0, 0, 1, 0, 0], "gen_p28_0": [0, 1, 0, 0, 0],
         "gen_p28_1": [0, 0, 0, 0, 1], "real_m28_q1": [0, 0, 0, 1, 0], "gen_shortpair_0": [0, 0, 1, 0, 0]}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--maps", required=True)
    parser.add_argument("--variant", action="append", default=[])
    parser.add_argument("--seeds", default="1,2,3")
    parser.add_argument("--budget", type=float, default=22.0)
    parser.add_argument("--threads", type=int, default=4)
    parser.add_argument("--jobs", type=int, default=2)
    parser.add_argument("--pair-seconds", type=int, default=240)
    parser.add_argument("--bin", default=str(ROOT / "cpp/hexudon_hf.exe"))
    parser.add_argument("--pair-bin", default=str(ROOT / "cpp/pair_study.exe"))
    parser.add_argument("--tag", default="hf")
    args = parser.parse_args()
    binary = str(Path(args.bin).resolve())
    work = BENCH / "work" / args.tag
    out = BENCH / "results" / f"{args.tag}.json"
    rows = json.loads(out.read_text(encoding="utf-8")) if out.exists() else []
    done = {(r["variant"], r["seed"], r["map"]) for r in rows if "score" in r}
    maps = args.maps.split(",")
    cfgs = {m: json.loads((BENCH / "maps" / f"{m}.json").read_text(encoding="utf-8-sig")) for m in maps}

    def frame_dir(m):
        folder = work / "frames" / m
        if not (folder / "done").exists():
            shutil.rmtree(folder, ignore_errors=True)
            folder.mkdir(parents=True)
            prepare(cfgs[m], KINDS[m], folder, binary=binary)
            made = frames(cfgs[m], KINDS[m], folder, binary, str(Path(args.pair_bin).resolve()), args.pair_seconds,
                          args.threads)
            (folder / "done").write_text(json.dumps(made), encoding="utf-8")
            print(f"khung {m}: {made}", flush=True)
        return folder

    with ThreadPoolExecutor(args.jobs) as pool:
        dirs = dict(zip(maps, pool.map(frame_dir, maps)))

    jobs = []
    for seed in args.seeds.split(","):
        for spec in args.variant or ["base="]:
            name, _, extra = spec.partition("=")
            for m in maps:
                if (name, seed, m) not in done:
                    jobs.append((name, seed, m, [*DEFAULT_FLAGS, *shlex.split(extra), "--seed", seed]))

    def run(job):
        name, seed, m, flags = job
        folder = work / f"{name}_s{seed}" / m
        row = play(cfgs[m], KINDS[m], args.budget, args.threads, folder, binary, flags,
                   pair_from=str(dirs[m]))
        row.update(variant=name, seed=seed, map=m)
        print(f"{name:8} s{seed} {m:16} {row['score']} D/ngày {row['daily']} max {row['max_secs']}s "
              f"lỗi {row['failures']}", flush=True)
        return row

    with ThreadPoolExecutor(args.jobs) as pool:
        for row in pool.map(run, jobs):
            rows.append(row)
            out.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")

    print("\nbiến thể   lượt  ΣD    ΣQ   (cùng tập seed × map)")
    by = {}
    for r in rows:
        by.setdefault(r["variant"], {})[(r["seed"], r["map"])] = r["score"]
    common = set.intersection(*(set(v) for v in by.values())) if by else set()
    for name, got in by.items():
        d = sum(got[k][1] for k in common)
        q = sum(got[k][2] for k in common)
        print(f"{name:10} {len(common):4} {d:5} {q:5}")
    for m in maps:
        cells = " | ".join(f"{name} " + " ".join(f"{got[k][1]}/{got[k][2]}" for k in sorted(common) if k[1] == m)
                           for name, got in by.items())
        print(f"  {m:16} {cells}")


if __name__ == "__main__":
    main()
