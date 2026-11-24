"""Practice: nộp một kế hoạch cả trận đã chạy offline (`hexudon solve`) lên máy chủ.

    python -X utf8 experiments/practice_submit.py Q1=plan.txt Q2=plan.json ... --match 28 [--dry-run] [--save DIR]

- plan.txt: file ra của `cpp/hexudon.exe solve` (dòng kinds/score/day); plan.json: {"kinds", "days"}.
- Mô phỏng lại bằng simulator Python trên config tải từ máy chủ; ngày nào không hợp lệ thì dừng.
- Chỉ reset rồi nộp khi điểm mô phỏng hơn điểm máy chủ đang có; trước mỗi ngày đối chiếu trạng thái
  máy chủ với mô phỏng (lệch thì dừng). Chỉ dùng cho Practice (một đội, tất định), không cho trận thi.
- --save DIR: ghi plan đã kiểm tra thành DIR/<câu>.json.
"""
import argparse
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from hexudon.live_api import LiveAPI, resolve_game_id  # noqa: E402
from hexudon.model import Board, State  # noqa: E402
from hexudon.practice_best import server_score, submit  # noqa: E402
from hexudon.simulator import simulate_day  # noqa: E402


def load_plan(path):
    if path.suffix == ".json":
        data = json.loads(path.read_text(encoding="utf-8"))
        return data["kinds"], data["days"]
    kinds, days = None, []
    for line in path.read_text(encoding="utf-8").splitlines():
        parts = line.split()
        if not parts or parts[0] == "score":
            continue
        if parts[0] == "kinds":
            kinds = [int(x) for x in parts[1:]]
        elif parts[0] == "day":
            days.append([])
        else:
            days[-1].append([int(x) for x in parts])
    return kinds, days


def replay(board, kinds, days):
    state = State.initial(board, kinds)
    for day, actions in enumerate(days):
        result = simulate_day(board, state, actions, board.day_steps[day])
        if not result.valid:
            raise ValueError(f"ngày {day + 1} không hợp lệ: {result.errors[:3]}")
        state = result.state
    return list(state.score())


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("plans", nargs="+", help="CÂU=đường_dẫn_plan, ví dụ Q1=out/q1.txt")
    parser.add_argument("--match", type=int, help="Mã trận Practice chứa câu (ví dụ 28)")
    parser.add_argument("--dry-run", action="store_true", help="Chỉ mô phỏng và so với máy chủ, không nộp")
    parser.add_argument("--save", help="Thư mục ghi plan đã kiểm tra (<câu>.json)")
    parser.add_argument("--env", default=str(ROOT / ".env"))
    args = parser.parse_args()
    api = LiveAPI(args.env)
    for item in args.plans:
        name, path = item.split("=", 1)
        game_id = resolve_game_id(api, name, args.match, practice=True)
        kinds, days = load_plan(Path(path))
        board = Board.from_dict(api.request("GET", "/api/game/config", game_id=game_id, timeout=10))
        score = replay(board, kinds, days)
        current = server_score(api, game_id)
        status = api.request("GET", "/api/game/state", game_id=game_id, timeout=10).get("status")
        print(f"{name}: mô phỏng {tuple(score)}, đội hình {kinds}; máy chủ {current} ({status})", flush=True)
        plan = {"score": score, "kinds": kinds, "days": days}
        if args.save:
            Path(args.save).mkdir(parents=True, exist_ok=True)
            (Path(args.save) / f"{name}.json").write_text(json.dumps(plan), encoding="utf-8")
        if args.dry_run or tuple(score) <= tuple(current):
            print("  không nộp (chạy thử hoặc không hơn máy chủ)", flush=True)
            continue
        if status != "selecting_agents":
            api.request("POST", "/api/game/practice/reset", body={"game_id": game_id}, timeout=10)
            time.sleep(1)
        ok = submit(api, game_id, board, plan, lambda text: print(text, flush=True))
        time.sleep(2)
        after = server_score(api, game_id)
        print(f"  nộp {'đủ' if ok else 'DỞ'}; máy chủ chấm {after} "
              f"({'khớp' if list(after) == score else 'LỆCH'} mô phỏng)", flush=True)


if __name__ == "__main__":
    main()
