"""Máy B (máy phụ) khi thi: tính khung cặp ngày ngắn và (tuỳ chọn) lập bài dự phòng mỗi ngày. Chỉ GET, không nộp.

python -X utf8 -m hexudon.machine_b <game_id> --dest "\\\\MAY-A\\hexudon\\results\\live\\<game>_<team>\\cpp" [--portfolio]

Khung cặp ngày ngắn:
1. Đọc config; `hexudon pairs` cho biết cặp ngày ngắn (a, b) và hạn chót (đầu ngày `deadline`). Cặp chỉ
   phụ thuộc daySteps, nên bắt đầu ngay với P = số xe - 1, không đợi máy A chọn xe (thêm ~30 s).
2. Theo dõi đội hình máy A chọn (/api/game/state); P thật khác thì dừng và tính lại khung.
3. Lần lượt từng cặp theo hạn chót: pair_study tới sát hạn chót (trừ --margin giây).
4. Chép sang --dest/pair_<a>_<b>.txt (ghi .tmp rồi đổi tên); client máy A truyền mọi file khung đã có
   qua --pair-wait ở mỗi lần gọi `day`. Khung "KHÔNG khả thi" hoặc cặp không còn 60 s thì bỏ.

Portfolio theo ngày (--portfolio, vẫn là một lượt chạy của trận):
5. Mỗi ngày máy A ghi trạng thái thật vào --dest/state_XX.txt (.tmp rồi đổi tên). Máy B đọc đúng file đó (cả
   lượt đứng trên đường của đội mình hai ngày trước, thứ máy B không tự biết), GET hạn ngày, chạy `hexudon day`
   với seed khác tới còn --peer-margin giây trước hạn, rồi ghi --dest/day_XX_seedB.txt (dòng đầu
   `state <mã băm trạng thái>`). Máy A chạy với --peer-dir <thư mục đó>: sau khi C++ của mình xong thì
   chọn bài tốt hơn giữa hai máy rồi nộp.
6. Khi pair_study đang chạy, portfolio chỉ dùng --portfolio-threads luồng (khung cặp ngày ưu tiên); còn lại dùng
   toàn bộ --threads.
"""

import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
import threading
import time

from .cpp_bridge import (DEFAULT_FLAGS, PEER_BEAT, PIPE_MARK, ROOT, binary_for, pair_env, pair_files, pair_name, peer_name,
                         peer_warm_name, saved_mode, short_pairs, state_digest, write_problem)
from .live_api import LiveAPI, env_values


EASY_SLACK = 1.2  # giây chừa trên đề dễ: máy B ghi xong bài trước khi C++ máy A xong (~easy_seconds)


def own_kinds(state, team):
    own = state.get("teams", {}).get(str(team), {})
    agents = own.get("agents") or []
    kinds = [a.get("kind") for a in agents if isinstance(a, dict)]
    return kinds if kinds and all(k in (0, 1) for k in kinds) and own.get("types_selected") else None


def seconds_until_day(state, config, day, per_day=None):
    """Ước số giây tới đầu ngày `day` (0-based) theo thời gian còn lại máy chủ báo.

    per_day: giây thật mỗi ngày thay cho daySeconds (Practice không có hạn: máy A sang ngày sau khi lập xong bài)."""
    current = state.get("day", -1)
    secs = per_day or config.get("daySeconds") or [30] * len(config["daySteps"])
    if current is None or current < 0:
        left = state.get("selection_deadline_in") or 0
        return left + sum(secs[:day])
    left = state.get("day_deadline_in") or 0
    return left + sum(secs[current + 1:day])


def log(message):
    print(message, flush=True)


STARTED = time.monotonic()  # lúc tiến trình máy B khởi động (Practice --practice-lead đếm từ đây)
STOP = threading.Event()  # máy B dừng hẳn (tập dượt: giả lập máy B chết giữa trận, HEXUDON_B_DIE_AT giây)


def heartbeat(dest, every=1.0):
    """Ghi dest/machine_b.alive mỗi giây (bộ đếm tăng). Máy A không thấy file đổi ~6 s thì tự chạy như một máy.

    Không ghi được (mất mạng LAN, thư mục chia sẻ hỏng) quá 3 s liền thì báo to mỗi 15 s và thử lại. Lỗi thoáng
    qua (Windows từ chối đổi tên khi máy A đang đọc file) thì thử lại ngay vài lần, không báo.
    """
    count, warned, failing = 0, 0.0, None
    while not STOP.is_set():
        count += 1
        try:
            tmp = dest / (PEER_BEAT + ".tmp")
            tmp.write_text(f"{count} {time.time():.1f}\n", encoding="utf-8")
            for attempt in range(5):
                try:
                    os.replace(tmp, dest / PEER_BEAT)
                    break
                except PermissionError:
                    if attempt == 4:
                        raise
                    time.sleep(0.05)
            if failing is not None and time.monotonic() - failing > 3:
                log(f"Nhịp tim: ghi lại được vào {dest}.")
            failing = None
        except OSError as error:
            failing = failing or time.monotonic()
            if time.monotonic() - failing > 3 and time.monotonic() - warned > 15:
                warned = time.monotonic()
                log(f"!!! KHÔNG ghi được nhịp tim vào {dest} ({error}). Máy A sẽ tự chạy một máy. Kiểm tra "
                    f"dây/switch, ping máy A, quyền ghi thư mục chia sẻ.")
        STOP.wait(every)


def wait_for_dest(dest):
    """Chờ tới khi tạo/ghi được thư mục đích (đường dẫn mạng có thể chưa lên); báo mỗi 10 s."""
    warned = 0.0
    while True:
        try:
            dest.mkdir(parents=True, exist_ok=True)
            probe = dest / "machine_b.probe"
            probe.write_text("ok", encoding="utf-8")
            probe.unlink()
            return
        except OSError as error:
            if time.monotonic() - warned > 10:
                warned = time.monotonic()
                log(f"!!! Chưa ghi được vào {dest} ({error}); thử lại. Máy A vẫn chạy một mình được.")
            time.sleep(1)


def pair_loop(api, args, config, work, dest, pairs, threads, actual_patrols, busy):
    """Lần lượt từng cặp theo hạn chót; mỗi cặp dùng thời gian tới sát hạn của nó (tính lại sau cặp trước).

    Cặp không còn ≥ --pair-min-seconds (mặc định 60) thì bỏ (máy A tự đặt trước đường tuần tự cho cặp đó).
    `busy` bật khi pair_study chạy.
    """
    for a, b, deadline, patrols in sorted(pairs, key=lambda p: p[2]):
        if STOP.is_set():
            return
        patrols = actual_patrols() or patrols
        name = pair_name(a, b)
        out = work / name
        while True:
            state = api.request("GET", "/api/game/state", game_id=args.game_id, timeout=10)
            per_day = None
            if args.practice:  # máy A lập bài ~(daySeconds - 4) s rồi sang ngày ngay, +1 s gửi/nhận
                secs = config.get("daySeconds") or [30] * len(config["daySteps"])
                per_day = [(args.practice_seconds or s - 4.0) + 1.0 for s in secs]
                lead = getattr(args, "practice_lead", 0.0)
                if lead and (state.get("day") is None or state.get("day", -1) < 0):
                    # Máy A (--practice-selection) giữ cửa sổ chọn xe `lead` giây như khi thi, tính từ lúc khởi
                    # động (máy B khởi động trước A ~1 s nên ước này hơi thiếu, an toàn).
                    left = max(state.get("selection_deadline_in") or 0, lead - (time.monotonic() - STARTED))
                    state = dict(state, selection_deadline_in=left)
            budget = min(args.max_seconds, seconds_until_day(state, config, deadline, per_day) - args.margin)
            if budget < getattr(args, "pair_min_seconds", 60.0):  # rehearse_timed tự dựng args, không có cờ này
                log(f"Cặp ngày {a + 1}-{b + 1}: chỉ còn {budget:.0f} s trước hạn chót đầu ngày {deadline + 1}; bỏ qua.")
                break
            log(f"Cặp ngày {a + 1}-{b + 1}, hạn chót đầu ngày {deadline + 1}: pair_study P={patrols}, "
                f"{budget:.0f} s, {threads} luồng.")
            if out.exists():
                out.unlink()
            log_path = work / (name + ".log")
            with open(log_path, "w", encoding="utf-8") as pair_log:
                busy.set()
                proc = subprocess.Popen([str(Path(args.pair_bin).resolve()), str(work / "problem.txt"), str(patrols),
                                         str(a), str(b), str(int(budget)), "1", str(out)],
                                        stdout=pair_log, stderr=subprocess.STDOUT,
                                        env=pair_env(config, patrols, threads))
                restart = False
                try:
                    while proc.poll() is None:
                        time.sleep(2)
                        if STOP.is_set():
                            proc.kill()
                            proc.wait()
                            return
                        real = actual_patrols()
                        if real is not None and real != patrols:
                            log(f"Máy A chọn {real} xe tuần tra (không phải {patrols}); tính lại khung.")
                            proc.kill()
                            proc.wait()
                            patrols, restart = real, True
                            break
                finally:
                    busy.clear()
            if restart:
                continue
            output = log_path.read_text(encoding="utf-8", errors="replace")
            log(output[-300:])
            if not out.exists() or "KHÔNG" in output:
                log(f"Cặp ngày {a + 1}-{b + 1}: khung không khả thi hoặc lỗi; không gửi.")
                break
            tmp = dest / (name + ".tmp")
            shutil.copyfile(out, tmp)
            os.replace(tmp, dest / name)
            log(f"Đã gửi khung sang {dest / name}.")
            break


def plan_key(body, pick=None):
    """Khóa xếp bài máy B (giống CppSession.best): loại hôm nay, rồi D/Q nhìn trước (dòng look), rồi suất hôm nay.

    pick="today" (hoặc HEXUDON_PICK=today): bỏ look, chỉ (loại, suất) hôm nay.
    """
    score = next((l.split() for l in body.splitlines() if l.startswith("score")), None)
    look = next((l.split() for l in body.splitlines() if l.startswith("look")), None)
    brands, servings = (int(score[1]), int(score[2])) if score and len(score) >= 3 else (-1, -1)
    if (pick or os.environ.get("HEXUDON_PICK")) == "today" or not look or len(look) < 4:
        return (brands, servings)
    return (brands, int(look[2]), int(look[3]), servings)


def peer_day(binary, problem, text, day, folder, dest, budget, threads, flags, runs=1, parallel=True, warm_alts=()):
    """Một ngày portfolio: lập bài từ trạng thái `text` (file máy A), ghi dest/day_XX_seedB.txt.

    runs > 1: chạy bấy nhiêu seed (seed trong flags + 100·i), song song chia đều `threads` (parallel=False: lần lượt,
    mỗi lượt đủ `threads`, chỉ dùng khi đo), rồi gửi bài tốt nhất theo plan_key. Khung cặp ngày lấy từ dest (chỉ
    khung khả thi đã gửi máy A: hai máy dùng cùng khung). Trả dòng score hoặc None.

    Warm: mỗi run có warm riêng; hôm qua nộp bài máy A (hoặc run khác thắng) thì warm đó không khớp trạng thái,
    nên solver thử --warm-alt: bản chép warm.txt của máy A (warm_alts) rồi warm của run thắng hôm qua (dest/
    day_XX_seedB.warm). Warm của run thắng hôm nay gửi kèm bài để máy A nạp khi chọn bài B.
    """
    state_path = folder / f"state_{day + 1:02d}.txt"
    state_path.write_bytes(text)
    if not (folder / "cache.bin").exists() and (dest / "cache.bin").exists():
        try:
            shutil.copyfile(dest / "cache.bin", folder / "cache.bin")
        except OSError:  # không chép được: `day` tự chia vùng trong giới hạn thời gian
            pass
    frames = pair_files(dest)
    base = list(flags)
    seed = 2
    if "--seed" in base:
        i = base.index("--seed")
        seed = int(base[i + 1])
        del base[i:i + 2]
    each = max(1, threads // runs) if parallel else threads
    alts = [Path(p) for p in warm_alts] + ([dest / peer_warm_name(day - 1)] if day >= 1 else [])
    alts = [str(p) for p in alts if p.exists()]
    jobs = []
    for k in range(runs):
        tag = "" if k == 0 else f"_{k + 1}"
        out = folder / f"cpp_{day + 1:02d}{tag}.txt"
        if out.exists():
            out.unlink()
        # mỗi lượt một cache/warm riêng: các tiến trình song song không ghi chồng lên nhau
        cache = folder / ("cache.bin" if k == 0 else f"cache{tag}.bin")
        if k and not cache.exists() and (folder / "cache.bin").exists():
            shutil.copyfile(folder / "cache.bin", cache)
            if (folder / "cache.bin.mode").exists():
                shutil.copyfile(folder / "cache.bin.mode", str(cache) + ".mode")
        cmd = [str(binary), "day", str(problem), str(state_path), str(out), "--budget-ms", str(int(budget * 1000)),
               "--threads", str(each), "--cache", str(cache), "--warm", str(folder / f"warm{tag}.txt"), *base,
               "--seed", str(seed + 100 * k)]
        if frames:
            cmd += ["--pair-wait", ",".join(str(f) for f in frames)]
        if alts:
            cmd += ["--warm-alt", ",".join(alts)]
        jobs.append((cmd, out, folder / f"cpp_{day + 1:02d}{tag}.log"))

    def run(job):
        cmd, out, log_path = job
        with open(log_path, "w", encoding="utf-8") as day_log:
            proc = subprocess.Popen(cmd, stdout=day_log, stderr=subprocess.STDOUT)
            try:
                proc.wait(timeout=budget + 1.5)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
        return out.read_text(encoding="utf-8") if proc.returncode == 0 and out.exists() else None

    if parallel and runs > 1:
        results = [None] * runs
        workers = [threading.Thread(target=lambda i=i: results.__setitem__(i, run(jobs[i]))) for i in range(runs)]
        for w in workers:
            w.start()
        for w in workers:
            w.join()
    else:
        results = [run(job) for job in jobs]
    found = [r for r in results if r]
    if not found:
        return None
    best = max(found, key=plan_key)
    k = results.index(best)
    warm = folder / f"warm{'' if k == 0 else f'_{k + 1}'}.txt"
    try:  # trước file bài: máy A chọn bài B rồi sang ngày sau mới đọc warm này
        if warm.exists():
            wtmp = dest / (peer_warm_name(day) + ".tmp")
            shutil.copyfile(warm, wtmp)
            os.replace(wtmp, dest / peer_warm_name(day))
    except OSError:
        pass
    body = f"state {state_digest(state_path)}\n" + best
    tmp = dest / (peer_name(day) + ".tmp")
    tmp.write_text(body, encoding="utf-8")
    os.replace(tmp, dest / peer_name(day))
    line = next((line for line in body.splitlines() if line.startswith("score")), "score ?")
    return line + (f" (tốt nhất {len(found)}/{runs} seed)" if runs > 1 else "")


def portfolio_loop(api, args, config, dest, folder, busy):
    """Mỗi ngày: đọc trạng thái máy A ghi, lập bài bằng `hexudon day` (seed khác), ghi bài sang --dest.

    Cache phân vùng: chép cache.bin máy A đã dựng (`prep` lúc chọn xe, cùng đề và đội hình) thay vì tự dựng.
    """
    days = len(config["daySteps"])
    secs = config.get("daySeconds") or [30] * days
    problem = write_problem(config, folder)
    binary = binary_for(config, args.bin)
    flags = (args.flags.split() if args.flags else list(DEFAULT_FLAGS)) + ["--seed", str(args.seed)]
    day, idle = 0, time.monotonic()
    server_day, asked_day, seen_any = None, -1e9, False
    while day < days and not STOP.is_set():
        # đến muộn (đã có trạng thái ngày sau): bỏ các ngày đã qua. Chỉ nhảy tới ngày máy chủ đang chạy (giải trước đi
        # trước 1 ngày): Mock dùng lại cùng ID nên thư mục có thể còn state_10.txt của vòng cũ.
        later = next((d for d in range(days - 1, day, -1) if (dest / f"state_{d + 1:02d}.txt").exists()), None)
        if later is not None:
            if time.monotonic() - asked_day > 10:
                asked_day = time.monotonic()
                try:
                    server_day = api.request("GET", "/api/game/state", game_id=args.game_id, timeout=5).get("day")
                except Exception:
                    server_day = None
            if not isinstance(server_day, int) or later <= max(server_day, 0) + 1:
                day = later
                continue
        path = dest / f"state_{day + 1:02d}.txt"
        if not path.exists():
            # chưa có ngày nào của lượt này (máy A đang chờ vòng mới mở): "finished" là của vòng cũ, chờ tiếp
            if seen_any and time.monotonic() - idle > 120:
                idle = time.monotonic()
                try:
                    if api.request("GET", "/api/game/state", game_id=args.game_id, timeout=10).get("status") in (
                            "finished", "ended", "completed"):
                        log("Portfolio: trận đã kết thúc.")
                        return
                except Exception:  # mạng chập chờn: hỏi lại lần sau
                    pass
            time.sleep(0.2)
            continue
        idle = seen = time.monotonic()  # máy B hỏi file mỗi 0,2 s: lúc thấy file ≈ lúc máy A bắt đầu C++
        seen_any = True
        text = path.read_bytes()
        # warm.txt của máy A lúc này là của ngày hôm qua (solver A đã thoát trước khi ghi state ngày mới; solver hôm
        # nay chỉ ghi lại lúc xong): chép giữ để mọi run của B thử khi hôm qua nộp bài máy A.
        warm_a = folder / "warm_A.txt"
        try:
            if (dest / "warm.txt").exists():
                shutil.copyfile(dest / "warm.txt", warm_a)
            elif warm_a.exists():
                warm_a.unlink()
        except OSError:
            pass
        asked = time.monotonic()
        easy = bool(args.easy_seconds) and saved_mode(dest) == "easy"
        try:
            # Đề dễ: cả ngày chỉ có khoảng easy_seconds, không để máy chủ chậm ăn hết thời gian; GET quá 1,5 s thì
            # ước hạn theo config như khi mất mạng.
            remote = api.request("GET", "/api/game/state", game_id=args.game_id, timeout=1.5 if easy else 5)
        except Exception:
            remote = {}
        if remote.get("status") in ("finished", "ended", "completed"):
            log("Portfolio: trận đã kết thúc.")
            return
        if isinstance(remote.get("day"), int) and remote["day"] > day:
            day += 1  # trạng thái cũ: ngày này đã qua
            continue
        left = remote.get("day_deadline_in") if remote.get("day") == day else None
        if left is None and day >= 1 and remote.get("day") == day - 1 and remote.get("day_deadline_in") is not None:
            # Máy A giải trước (ghi trạng thái dự đoán của ngày này trong ngày hôm trước): bài phải xong trước lúc
            # ngày này mở, tức hạn của ngày đang chạy trên máy chủ.
            left = remote["day_deadline_in"]
        opening = None
        if left is None and day == 0 and remote.get("selection_deadline_in") is not None:
            # Máy A chạy sớm ngày 1 trong cửa sổ chọn xe (ghi state_01.txt trước khi ngày mở): hạn ngày 1 = lúc
            # đóng chọn xe + daySeconds[0]; đề dễ máy A tính tới lúc ngày mở.
            opening = remote["selection_deadline_in"]
            # Máy A giải trước ngày sau thì nộp bài ngày 1 ngay lúc ngày 1 mở: bài B phải xong trước lúc đó.
            left = opening if (dest / PIPE_MARK).exists() else opening + secs[0]
        if left is None or (args.practice and left <= 0):
            # Không rõ hạn (mất mạng) hoặc Practice (máy chủ báo hạn 0 vì không tính giờ): ước theo config.
            left = (args.practice_seconds if args.practice and args.practice_seconds else secs[day]) - 1.0
        budget = left - args.peer_margin - (time.monotonic() - asked)
        if args.easy_seconds and saved_mode(dest) == "easy":
            # Đề dễ: máy A chốt bài khi C++ của nó xong (~easy_seconds sau khi ghi state_XX.txt). Bài máy B phải có
            # trước lúc đó, không thì bị bỏ; tính từ lúc thấy file (không dùng mtime: đồng hồ hai máy có thể lệch).
            cap = args.easy_seconds
            if opening is not None:
                cap = max(cap, opening - .3)
            budget = min(budget, cap - EASY_SLACK - (time.monotonic() - seen))
        if budget < (1.0 if args.easy_seconds and saved_mode(dest) == "easy" else 2):
            log(f"Portfolio ngày {day + 1}: chỉ còn {left:.1f} s; bỏ qua.")
            day += 1
            continue
        threads = args.portfolio_threads if busy.is_set() else args.threads
        score = peer_day(binary, problem, text, day, folder, dest, budget, threads, flags,
                         runs=1 if busy.is_set() else args.portfolio_runs,
                         warm_alts=[warm_a] if warm_a.exists() else [])
        if score:
            log(f"Portfolio ngày {day + 1}: {score}, {budget:.1f} s, {threads} luồng, đã ghi {dest / peer_name(day)}.")
        else:
            log(f"Portfolio ngày {day + 1}: solver không có bài.")
        day += 1


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("game_id", nargs="?", help="ID trận; bỏ trống thì lấy HEXUDON_GAME_ID trong .env")
    parser.add_argument("--dest", help="Thư mục cpp của máy A (đường dẫn mạng hoặc ổ chia sẻ)")
    parser.add_argument("--share", help="Thư mục chia sẻ results/live của máy A; thay cho --dest, tự thêm <ID trận>_<mã đội>/cpp")
    parser.add_argument("--env", default=str(ROOT / ".env"))
    parser.add_argument("--base-url", default=None, help="Mặc định HEXUDON_BASE_URL trong .env")
    parser.add_argument("--bin", default=str(ROOT / "cpp" / "hexudon.exe"))
    parser.add_argument("--pair-bin", default=str(ROOT / "cpp" / "pair_study.exe"))
    parser.add_argument("--threads", type=int, default=os.cpu_count() or 8)
    parser.add_argument("--margin", type=float, default=12.0, help="Giây chừa trước hạn chót để chép file")
    parser.add_argument("--max-seconds", type=float, default=300.0)
    parser.add_argument("--work", default=str(ROOT / "results" / "machine_b"))
    parser.add_argument("--poll", type=float, default=1.0)
    parser.add_argument("--portfolio", action="store_true",
                        help="Mỗi ngày lập thêm một bài bằng seed khác cho máy A chọn (máy A chạy với --peer-dir)")
    parser.add_argument("--portfolio-threads", type=int, default=None,
                        help="Luồng cho portfolio khi pair_study đang chạy (mặc định 1/3 --threads)")
    parser.add_argument("--peer-margin", type=float, default=3.0,
                        help="Portfolio dừng trước hạn ngày bấy nhiêu giây (máy A dừng ở --cpp-margin = 2 s)")
    parser.add_argument("--seed", type=int, default=2, help="Seed solver của máy B (máy A dùng 1)")
    parser.add_argument("--portfolio-runs", type=int, default=None,
                        help="Số seed máy B chạy song song mỗi ngày (chia đều --threads), gửi bài tốt nhất; mặc định "
                             "--threads // 5 trong [1, 4] (16 luồng: 3 seed × 5 luồng)")
    parser.add_argument("--easy-seconds", type=float, default=0.0,
                        help="Đề dễ (cache.bin.mode của máy A = easy): dừng kịp trước khi máy A chốt bài sau ngần ấy "
                             "giây (bằng --cpp-easy-seconds của client); 0 (mặc định) = luôn chạy tới sát hạn ngày")
    parser.add_argument("--flags", default="",
                        help="Cờ solver day cho portfolio (rỗng = DEFAULT_FLAGS); phải giống --cpp-flags của máy A")
    parser.add_argument("--practice", action="store_true",
                        help="Practice (không tính giờ, máy chủ báo hạn ngày 0): lập bài theo daySeconds của config, "
                             "không tính khung cặp ngày (máy A --single-machine tự tính trước ngày 1)")
    parser.add_argument("--practice-pairs", action="store_true",
                        help="Practice: vẫn tính khung cặp ngày ngắn trong lúc trận chạy như khi thi (máy A không "
                             "--single-machine); mặc định Practice để máy A tính khung trước ngày 1")
    parser.add_argument("--practice-seconds", type=float, default=0.0,
                        help="Practice: giây mỗi ngày bằng --seconds của máy A (vd. 60); 0 = daySeconds của config")
    parser.add_argument("--practice-lead", type=float, default=0.0,
                        help="Practice: máy A chạy --practice-selection S (giữ cửa sổ chọn xe S giây như khi thi): "
                             "hạn khung cặp ngày tính thêm phần còn lại của S kể từ lúc máy B khởi động. 0 = tắt")
    parser.add_argument("--pair-min-seconds", type=float, default=60.0,
                        help="Cặp ngày ngắn còn ít hơn chừng này giây tới hạn chót thì bỏ, không tính khung")
    args = parser.parse_args()
    env = env_values(args.env)
    args.game_id = args.game_id or env.get("HEXUDON_GAME_ID")
    if not args.game_id:
        parser.error("Cần ID trận (tham số hoặc HEXUDON_GAME_ID trong .env).")
    api = LiveAPI(args.env, args.base_url)
    if not args.dest:
        if not args.share:
            parser.error("Cần --share (thư mục chia sẻ của máy A) hoặc --dest.")
        team = env.get("HEXUDON_TEAM_ID") or api.team_id
        args.dest = str(Path(args.share) / f"{args.game_id.split(':')[0]}_{team}" / "cpp")
        print(f"Máy B ghi vào {args.dest}", flush=True)
    if args.portfolio_threads is None:
        args.portfolio_threads = max(2, args.threads // 3)
    if args.portfolio_runs is None:
        args.portfolio_runs = min(4, max(1, args.threads // 5))
    run(api, args)


def run(api, args):
    """Phần chạy của máy B với một đối tượng API bất kỳ (LiveAPI khi thi; máy chủ giả khi tập dượt)."""
    work = Path(args.work)
    work.mkdir(parents=True, exist_ok=True)
    config = api.request("GET", "/api/game/config", game_id=args.game_id, timeout=10)
    write_problem(config, work)
    cars = len(config["agents"])
    dest = Path(args.dest)
    wait_for_dest(dest)
    STOP.clear()
    threading.Thread(target=heartbeat, args=(dest,), daemon=True).start()
    die_at = os.environ.get("HEXUDON_B_DIE_AT")
    if die_at:  # chỉ để tập dượt đường lùi về một máy của máy A
        threading.Timer(float(die_at), lambda: (log("Giả lập máy B chết."), STOP.set())).start()
    log(f"Máy B ghi vào {dest}; nhịp tim {dest / PEER_BEAT} mỗi giây.")
    kinds = None

    def actual_kinds():
        nonlocal kinds
        if kinds is None:
            try:
                kinds = own_kinds(api.request("GET", "/api/game/state", game_id=args.game_id, timeout=10), api.team_id)
            except Exception:  # mạng chập chờn: thử lại lần sau
                return None
            if kinds:
                log(f"Đội hình máy A đã chọn: {kinds}")
        return kinds

    def actual_patrols():
        found = actual_kinds()
        return found.count(0) if found else None

    # Có cặp ngày ngắn hay không chỉ phụ thuộc daySteps; đội hình chỉ quyết định số xe tuần tra P.
    # Bắt đầu ngay với đội hình giả 1 xe tiếp tế (P = số xe - 1, pick gần như luôn chọn vậy), không đợi A
    # chọn xe: thêm ~30 s cho pair_study. Khi biết đội hình thật mà P khác thì chạy lại với P đúng.
    guess = [1] + [0] * (cars - 1) if cars > 1 else [0]
    pairs = ([] if args.practice and not args.practice_pairs
             else short_pairs(config, guess, work, binary=args.bin))
    busy = threading.Event()
    pair_threads = max(1, args.threads - args.portfolio_threads) if args.portfolio else args.threads
    worker = None
    if pairs:
        log(f"Cặp ngày ngắn: {[(a + 1, b + 1) for a, b, _, _ in pairs]}; bắt đầu ngay với P = {cars - 1}.")
        worker = threading.Thread(target=pair_loop, daemon=True,
                                  args=(api, args, config, work, dest, pairs, pair_threads, actual_patrols, busy))
        worker.start()
    elif not args.portfolio:
        log("Không có cặp ngày ngắn cần khung; máy B rảnh.")
        return
    if args.portfolio:
        log(f"Portfolio: seed {args.seed}, {args.portfolio_runs} seed/ngày, {args.threads} luồng "
            f"({args.portfolio_threads} khi pair_study chạy), "
            f"dừng trước hạn ngày {args.peer_margin} s; ghi bài vào {dest}.")
        portfolio_loop(api, args, config, dest, work / "portfolio", busy)
    if worker is not None:
        worker.join()


if __name__ == "__main__":
    sys.exit(main())
