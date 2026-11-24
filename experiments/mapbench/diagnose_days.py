"""Chẩn đoán ràng buộc chặn D: giải lại một ngày từ trạng thái thật với các nới lỏng.

python -X utf8 experiments/mapbench/diagnose_days.py <thư mục lượt day> <ngày 1-based ...> --budget 25 --threads 7
Biến thể: gốc | xăng đầy (mọi xe tuần tra đầy bình) | đường thông (traffic 0, bỏ stay1/stay2) | cả hai.
In D, Q của riêng ngày đó (dòng `score` của solver).
"""
import argparse, shutil, subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def variant(text, fuel_limit, kinds, full_fuel, clear, remap=None):
    out, section = [], None
    for line in text.splitlines():
        head = line.split()[0] if line.strip() else ""
        if head in ("traffic", "stay1", "stay2"):
            section = head
            if clear and head in ("stay1", "stay2"):
                out.append(f"{head} 0")
                continue
            out.append(line)
            continue
        if head in ("day", "kinds", "agent", "brands"):
            section = None
        if head == "agent" and full_fuel:
            index = sum(1 for l in out if l.startswith("agent "))
            pos = line.split()[1]
            out.append(f"agent {pos} {fuel_limit if kinds[index] == 0 else line.split()[2]}")
            continue
        if section == "traffic" and clear and head not in ("traffic",):
            out.append(f"{line.split()[0]} 0")
            continue
        if section == "traffic" and remap and head not in ("traffic",):
            pos, status = line.split()
            out.append(f"{pos} {remap.get(int(status), int(status))}")
            continue
        if section in ("stay1", "stay2") and clear:
            continue
        out.append(line)
    return "\n".join(out) + "\n"


def main():
    p = argparse.ArgumentParser()
    p.add_argument("run")
    p.add_argument("days", nargs="+", type=int)
    p.add_argument("--budget", type=float, default=25)
    p.add_argument("--threads", type=int, default=7)
    p.add_argument("--bin", default=str(ROOT / "cpp/hexudon.exe"))
    p.add_argument("--levels", action="store_true", help="Thay biến thể bằng: tắc->đông, đông->thông")
    a = p.parse_args()
    run = Path(a.run)
    problem = run / "problem.txt"
    fuel_limit = int(problem.read_text().split("\n")[-5].split()[0]) if False else None
    lines = problem.read_text().splitlines()
    # dòng nhiên liệu nằm sau danh sách xe: H, W, H dòng ô, NS, NS dòng, NA, vị trí, fuel
    h = int(lines[0].split()[0]); ns = int(lines[1 + h]); fuel_limit = int(lines[1 + h + ns + 3])
    work = run.parent / (run.name + "_diag")
    work.mkdir(exist_ok=True)
    shutil.copy(run / "cache.bin", work / "cache.bin")
    for day in a.days:
        text = (run / f"state_{day:02d}.txt").read_text()
        kinds = [int(x) for x in text.splitlines()[1].split()[1:]]
        row = []
        variants = [("gốc", "orig", False, False, None), ("xăng đầy", "fuel", True, False, None),
                    ("đường thông", "clear", False, True, None), ("cả hai", "both", True, True, None)]
        if a.levels:
            variants = [("tắc->đông", "jam2busy", False, False, {2: 1}), ("đông->thông", "busy2free", False, False, {1: 0})]
        for name, tag, full_fuel, clear, remap in variants:
            # Tên file không dấu: solver C++ trên Windows không mở được đường dẫn có ký tự Unicode.
            state = work / f"state_{day:02d}_{tag}.txt"
            state.write_text(variant(text, fuel_limit, kinds, full_fuel, clear, remap))
            out = work / f"out_{day:02d}_{tag}.txt"
            if out.exists():
                out.unlink()
            subprocess.run([a.bin, "day", str(problem), str(state), str(out), "--budget-ms", str(int(a.budget * 1000)),
                            "--threads", str(a.threads), "--cache", str(work / "cache.bin"), "--auto", "1",
                            "--rbeam", "3", "--rcands", "4", "--rdepth", "2", "--rkeep", "2"],
                           capture_output=True, timeout=a.budget + 30)
            score = next((l.split()[1:] for l in out.read_text().splitlines() if l.startswith("score")), None) \
                if out.exists() else None
            row.append(f"{name}: D={score[0] if score else '?'} Q={score[1] if score else '?'}")
        fuels = [l.split()[2] for l in text.splitlines() if l.startswith("agent")]
        print(f"ngày {day} (xăng đầu ngày {fuels}): " + " | ".join(row), flush=True)


if __name__ == "__main__":
    main()
