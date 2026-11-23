"""Sinh bộ map kiểm thử theo từng nhóm tình huống có thể làm mất D (không bám riêng map Practice).

python -X utf8 experiments/mapbench/make_maps.py --seeds 2

Nhóm (tham số chọn để phủ các tình huống D1–D9 trong kế hoạch):
  p28       giống trận 28: mỗi điểm một loại, xăng ~100, ngày ngắn, ngưỡng tắc ngẫu nhiên từ 1/2 tới 4/6
  old       giống Practice cũ: loại trùng nhau, xăng nhiều, ngày dài (generator profile btc)
  lowfuel   xăng 55–80 nhưng ngày dài: phải hẹn xe tiếp tế nhiều lần
  shortpair hai hoặc ba ngày ngắn liền nhau, ngưỡng tắc thấp (1/2, 2/3)
  eight     7–8 xe, 40 điểm / 40 loại
  big       80–100 điểm, 66–90 loại (vượt giới hạn 64 của solver C++ cũ)
  small     bản đồ 10–18 ô, 4–7 ngày, 3–4 xe
  crowd     như p28 nhưng players 46 (thi thật: mỗi lượt của mình chỉ là 1/46 lưu lượng)
Ngoài ra chép 5 đề trận 28 và 17 map cũ vào cùng thư mục (tiền tố real_).
"""

import argparse
import json
from pathlib import Path
import random
import shutil
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from hexudon.generator import BTC_TERRAIN, _connect  # noqa: E402

OUT = ROOT / "experiments/mapbench/maps"


def base_board(rng, width, height):
    size = width * height
    counts = [round(share * size) for share in BTC_TERRAIN]
    counts[0] += size - sum(counts)
    flat = [t for t, n in enumerate(counts) for _ in range(n)]
    rng.shuffle(flat)
    cells = [flat[r * width:(r + 1) * width] for r in range(height)]
    _connect(cells, width, height, rng)
    plains = [p for p in range(size) if cells[p // width][p % width] == 0]
    rng.shuffle(plains)
    return cells, plains


def build(rng, *, width, height, agents, spots, brands, stock, fuel, steps, busy, jam, players=1):
    cells, plains = base_board(rng, width, height)
    if len(plains) < agents + spots:
        spots = len(plains) - agents
        brands = min(brands, spots)
    starts = plains[:agents]
    positions = plains[agents:agents + spots]
    labels = list(range(brands)) + [rng.randrange(brands) for _ in range(spots - brands)]
    rng.shuffle(labels)
    return {"map": {"height": height, "width": width, "cells": cells},
            "spots": [{"pos": p, "brand": b, "stocks": stock()} for p, b in zip(positions, labels)],
            "agents": starts, "daySteps": steps, "fuelLimits": fuel,
            "busyThreshold": busy, "jammedThreshold": jam, "players": players,
            "daySeconds": [30.0] * len(steps), "agent_selection_time_limit": 30.0}


def family(name, seed):
    rng = random.Random(f"{name}-{seed}")
    thr = rng.choice([(1, 2), (2, 3), (2, 4), (3, 7), (4, 5), (4, 6)])
    if name in ("p28", "crowd"):
        n = 32
        cfg = build(rng, width=32, height=32, agents=5, spots=n, brands=n, stock=lambda: 5,
                    fuel=rng.randint(95, 110), steps=[rng.randint(64, 112) for _ in range(10)],
                    busy=thr[0], jam=thr[1], players=46 if name == "crowd" else 1)
    elif name == "old":
        from hexudon.generator import generate_config
        cfg = generate_config(1000 + seed, "btc")
    elif name == "lowfuel":
        cfg = build(rng, width=32, height=32, agents=5, spots=32, brands=rng.choice([20, 32]), stock=lambda: 5,
                    fuel=rng.randint(55, 80), steps=[rng.randint(80, 140) for _ in range(10)],
                    busy=thr[0], jam=thr[1])
    elif name == "shortpair":
        steps = [rng.randint(85, 115) for _ in range(10)]
        start = rng.randint(3, 6)
        for d in range(start, start + rng.choice([2, 3])):
            steps[d] = rng.randint(60, 66)
        low = rng.choice([(1, 2), (2, 3)])
        cfg = build(rng, width=32, height=32, agents=5, spots=32, brands=32, stock=lambda: 5,
                    fuel=rng.randint(95, 110), steps=steps, busy=low[0], jam=low[1])
    elif name == "eight":
        agents = rng.choice([7, 8])
        cfg = build(rng, width=32, height=32, agents=agents, spots=40, brands=40, stock=lambda: agents,
                    fuel=rng.randint(90, 160), steps=[rng.randint(64, 120) for _ in range(10)],
                    busy=thr[0], jam=thr[1])
    elif name == "big":
        spots = rng.randint(80, 100)
        cfg = build(rng, width=32, height=32, agents=6, spots=spots, brands=rng.randint(66, min(90, spots)),
                    stock=lambda: 6, fuel=rng.randint(120, 200), steps=[rng.randint(90, 160) for _ in range(10)],
                    busy=thr[0], jam=thr[1])
    elif name == "small":
        w, h = rng.randint(10, 18), rng.randint(10, 18)
        agents = rng.randint(3, 4)
        spots = max(6, (w + h) // 2)
        cfg = build(rng, width=w, height=h, agents=agents, spots=spots, brands=max(4, spots * 2 // 3),
                    stock=lambda: rng.randint(1, agents), fuel=rng.randint(30, 90),
                    steps=[rng.randint(30, 70) for _ in range(rng.randint(4, 7))], busy=thr[0], jam=thr[1])
    else:
        raise ValueError(name)
    cfg["bench"] = {"family": name, "seed": seed}
    return cfg


FAMILIES = ["p28", "old", "lowfuel", "shortpair", "eight", "big", "small", "crowd"]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--seeds", type=int, default=2)
    parser.add_argument("--real", nargs="*", default=[], help="Thêm file JSON đề thật (vd đề trận 28)")
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    for name in FAMILIES:
        for seed in range(args.seeds):
            cfg = family(name, seed)
            (OUT / f"gen_{name}_{seed}.json").write_text(json.dumps(cfg), encoding="utf-8")
    for path in sorted((ROOT / "experiments/data/maps").glob("*.json")):
        shutil.copy(path, OUT / f"real_old_{path.stem}.json")
    for path in args.real:
        shutil.copy(path, OUT / f"real_{Path(path).stem}.json")
    print(f"{len(list(OUT.glob('*.json')))} map trong {OUT}")


if __name__ == "__main__":
    main()
