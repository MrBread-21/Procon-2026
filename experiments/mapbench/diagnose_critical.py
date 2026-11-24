"""Chỉ cho thông những ô đường mà kế hoạch "đường thông" (đủ loại) đi qua; giải lại ngày đó.

python -X utf8 experiments/mapbench/diagnose_critical.py <thư mục lượt day> <ngày ...> --budget 25
Dùng out_XX_clear.txt do diagnose_days.py tạo. In số ô đường cần giữ thông và D đạt được.
"""
import argparse, json, subprocess, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from hexudon.cpp_bridge import read_actions  # noqa: E402


def neighbor(h, w, cells, pos, d):
    r, c = divmod(pos, w)
    shift = 1 if r % 2 == 0 else 0
    dr, dc = [(-1, shift - 1), (-1, shift), (0, 1), (1, shift), (1, shift - 1), (0, -1)][d]
    r, c = r + dr, c + dc
    return r * w + c if 0 <= r < h and 0 <= c < w and cells[r * w + c] != 3 else None


def road_cells(problem, state_text, actions):
    lines = problem.read_text().splitlines()
    h, w = map(int, lines[0].split())
    cells = [int(x) for row in lines[1:1 + h] for x in row.split()]
    starts = [int(l.split()[1]) for l in state_text.splitlines() if l.startswith("agent ")]
    used = set()
    for start, cmds in zip(starts, actions):
        pos = start
        for cmd in cmds:
            if cells[pos] == 1:
                used.add(pos)
            if cmd >= 0:
                pos = neighbor(h, w, cells, pos, cmd)
        if cells[pos] == 1:
            used.add(pos)
    return used


def main():
    p = argparse.ArgumentParser()
    p.add_argument("run"); p.add_argument("days", nargs="+", type=int)
    p.add_argument("--budget", type=float, default=25); p.add_argument("--threads", type=int, default=7)
    a = p.parse_args()
    run = Path(a.run); diag = run.parent / (run.name + "_diag"); problem = run / "problem.txt"
    for day in a.days:
        text = (run / f"state_{day:02d}.txt").read_text()
        cars = len([l for l in text.splitlines() if l.startswith("agent ")])
        plan = read_actions(diag / f"out_{day:02d}_clear.txt", cars)
        keep = road_cells(problem, text, plan)
        out_lines, section = [], None
        for line in text.splitlines():
            head = line.split()[0] if line.strip() else ""
            if head in ("traffic", "stay1", "stay2", "day", "kinds", "agent", "brands"):
                section = head
                out_lines.append(line); continue
            if section == "traffic":
                pos, status = map(int, line.split())
                out_lines.append(f"{pos} {0 if pos in keep else status}"); continue
            out_lines.append(line)
        state = diag / f"state_{day:02d}_critical.txt"; state.write_text("\n".join(out_lines) + "\n")
        out = diag / f"out_{day:02d}_critical.txt"
        if out.exists(): out.unlink()
        subprocess.run([str(ROOT / "cpp/hexudon.exe"), "day", str(problem), str(state), str(out), "--budget-ms",
                        str(int(a.budget * 1000)), "--threads", str(a.threads), "--cache", str(diag / "cache.bin"),
                        "--auto", "1", "--rbeam", "3", "--rcands", "4", "--rdepth", "2", "--rkeep", "2"],
                       capture_output=True, timeout=a.budget + 30)
        score = next((l.split()[1:] for l in out.read_text().splitlines() if l.startswith("score")), None) if out.exists() else None
        busy = sum(1 for l in text.split("traffic", 1)[1].split("stay1")[0].splitlines()[1:] if l.split() and l.split()[1] != "0")
        print(f"ngày {day}: kế hoạch đủ loại dùng {len(keep)} ô đường; đang đông/tắc {busy} ô; "
              f"chỉ thông {len(keep)} ô đó -> D={score[0] if score else '?'} Q={score[1] if score else '?'}", flush=True)


if __name__ == "__main__":
    main()
