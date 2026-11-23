"""Đẩy điểm Practice: chạy beam (practice_best.simulate_beam) với đội hình cố định cho nhiều câu song
song, lưu lượt tốt nhất từng câu và nộp ngay khi tốt hơn điểm máy chủ.

Quy tắc nộp giống toi_uu_practice: chỉ khi điểm mô phỏng > điểm máy chủ, bỏ qua câu in_progress,
đối chiếu trạng thái máy chủ với mô phỏng trước mỗi ngày (practice_best.submit). Chỉ một client nộp.

python -X utf8 experiments/practice_push.py Q10:01000 Q06:100000 --seeds 0 1 2 --beam 3 --seconds 4 --look 2
"""

import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import datetime
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from hexudon.live_api import LiveAPI
from hexudon.model import Board, State
from hexudon.practice_best import server_score, simulate_beam, submit
from hexudon.simulator import simulate_day

GAMES = {"Q01": "c57bfe4b-55ef-416f-893f-1ccaf86a8b87", "Q02": "145bdf65-54f2-41ad-a0e0-29783efdf9b3",
         "Q03": "ca50dfe3-0423-4c4d-be40-7520becda4cf", "Q04": "83f54883-4731-472e-bec2-f36f161b1374",
         "Q06": "764f35b8-83d2-45f8-99ef-8561a8ceeed3", "Q07": "66bb1d31-0e5e-44b7-a5db-88cb20e31775",
         "Q08": "777d23b7-18c9-498d-a2b0-fb5e6bcfd0d6", "Q09": "aedebf80-4659-4b77-ae06-0aa2e272baa5",
         "Q10": "483dd871-8ccf-402d-971b-9f17c4615a8a"}


def beam_job(params, *args):
    """Ghi đè tour.PARAMS trong tiến trình con rồi chạy simulate_beam."""
    from hexudon import tour
    tour.PARAMS.update(params)
    return simulate_beam(*args)


def replay(board, best):
    state = State.initial(board, best["kinds"])
    for day, actions in enumerate(best["days"]):
        checked = simulate_day(board, state, actions, board.day_steps[day])
        if not checked.valid:
            return None
        state = checked.state
    return state.score()


def try_submit(api, name, board, best, log):
    game = GAMES[name]
    sim = replay(board, best)
    status = api.request("GET", "/api/game/state", game_id=game, timeout=10).get("status")
    current = tuple(server_score(api, game))
    if sim is None or sim <= current:
        log(f"  {name}: {sim} không hơn máy chủ {current}; giữ.")
        return current
    if status == "in_progress":
        log(f"  {name}: máy chủ đang in_progress ({current}); bỏ qua, không reset.")
        return current
    if status != "selecting_agents":
        api.request("POST", "/api/game/practice/reset", body={"game_id": game}, timeout=10)
        time.sleep(1)
    ok = submit(api, game, board, best, log)
    time.sleep(2)
    after = tuple(server_score(api, game))
    log(f"  {name}: nộp {'đủ' if ok else 'một phần'} {sim}; máy chủ chấm {after} "
        f"({'khớp' if after == sim else 'KHÔNG khớp'}).")
    return after


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("targets", nargs="+", help="Câu:đội hình, vd Q10:01000")
    parser.add_argument("--seeds", type=int, nargs="+", default=[0])
    parser.add_argument("--beam", type=int, default=3)
    parser.add_argument("--seconds", type=float, default=4.0)
    parser.add_argument("--look", type=float, default=2.0)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--params", default="{}", help="JSON ghi đè tour.PARAMS (vd {\"road_damage\": true})")
    args = parser.parse_args()
    api = LiveAPI(str(ROOT / ".env"), "https://hexudon.hairbui76.id.vn")
    folder = ROOT / "results/practice_best" / (datetime.now().strftime("%Y%m%d_%H%M%S") + "_push")
    folder.mkdir(parents=True, exist_ok=True)

    def log(text):
        print(text, flush=True)
        with (folder / "log.txt").open("a", encoding="utf-8") as handle:
            handle.write(text + "\n")

    configs, boards, server, best = {}, {}, {}, {}
    for target in args.targets:
        name, layout = target.split(":")
        configs[name] = api.request("GET", "/api/game/config", game_id=GAMES[name], timeout=10)
        boards[name] = Board.from_dict(configs[name])
        server[name] = tuple(server_score(api, GAMES[name]))
        log(f"{name}: đội hình {layout}, máy chủ {server[name]}")
    jobs = [(t.split(":")[0], [int(c) for c in t.split(":")[1]], seed) for seed in args.seeds for t in args.targets]
    log(f"{len(jobs)} lượt, beam {args.beam}, {args.seconds}+{args.look} giây, {args.workers} tiến trình, "
        f"params {args.params}")
    with ProcessPoolExecutor(args.workers) as pool:
        futures = {pool.submit(beam_job, json.loads(args.params), configs[name], kinds, args.seconds, args.look, seed, args.beam):
                   (name, seed) for name, kinds, seed in jobs}
        for future in as_completed(futures):
            name, seed = futures[future]
            try:
                result = future.result()
            except Exception as error:
                log(f"{name} seed {seed}: lỗi {type(error).__name__}: {error}")
                continue
            if result is None:
                log(f"{name} seed {seed}: không hợp lệ")
                continue
            score = tuple(result["score"])
            log(f"{name} seed {seed}: {score} (máy chủ {server[name]})")
            if name not in best or score > tuple(best[name]["score"]):
                best[name] = result
                (folder / f"{name}.json").write_text(json.dumps(result), encoding="utf-8")
                if score > server[name] and not args.dry_run:
                    try:
                        server[name] = try_submit(api, name, boards[name], result, log)
                    except Exception as error:
                        log(f"  {name}: lỗi khi nộp {type(error).__name__}: {error}")
    log("Tổng kết: " + ", ".join(f"{n} {tuple(b['score'])}" for n, b in sorted(best.items())))


if __name__ == "__main__":
    main()
