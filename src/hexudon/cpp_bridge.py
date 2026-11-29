"""Cầu nối tới solver C++ (cpp/hexudon.exe, cpp/hexudon_big.exe) cho client thi theo ngày.

Mỗi ngày: ghi file đề và file trạng thái từ dữ liệu máy chủ, chạy `hexudon day` trong tiến trình con
với ngân sách gần hết ngày, đọc lệnh của ngày đó, kiểm tra bằng simulator Python. Client (live.py) nộp
nhanh một bài bằng tour Python trước; CppSession.choose() trả bài C++ để nộp lại.

Định dạng file trạng thái (thống nhất với solver C++):
    day <d>
    kinds <k0> <k1> ...
    agent <pos> <fuel>            (mỗi xe một dòng)
    brands <b...>                 (brand gốc đã phục vụ trong trận)
    traffic <n>  + n dòng "<pos> <0|1|2>"
    stay1 <n>    + n dòng "<pos> <count>"   (lượt của riêng đội mình ngày d-1)
    stay2 <n>    + n dòng "<pos> <count>"   (ngày d-2)
File ra của `day`: dòng `kinds`, `score`, `look L D Q`, NA dòng lệnh, dòng `stay p:c ...`. Mã thoát 0 là có
kế hoạch. Máy B (portfolio) ghi bài cùng định dạng, thêm dòng đầu `state <mã băm file trạng thái>`.
Binary thường chỉ nhận tối đa 64 điểm/loại (thoát mã 5): map lớn hơn dùng hexudon_big.exe.
"""

import hashlib
import os
from pathlib import Path
import subprocess
import threading
import time

from .simulator import simulate_day

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_BIN = ROOT / "cpp" / "hexudon.exe"
# --multi-easy 5: trận ≥ 5 đội thì đề HARD chơi dễ (contest_sim 24/30 đội: HARD tốn Q mà không giữ thêm D).
# --hard-busy-max 3: HARD theo cover mà busy × players > 3 (đường gần như không tắc) thì chơi dễ (Practice Q3 +17 Q).
DEFAULT_FLAGS = ("--auto", "2", "--rbeam", "3", "--rcands", "4", "--rdepth", "2", "--rkeep", "2",
                 "--multi-easy", "5", "--hard-busy-max", "3")
SKIP = ("kinds", "score", "day", "best", "stay", "look", "state")
SHORT_NEXT_FRAC = 0.6  # ngày sau "ngắn": ít hơn 0,6 × số bước trung bình (cùng ngưỡng --hshort-frac của solver)


def easy_cap(config, day, easy_seconds, short_seconds=0.0):
    """Giây cho C++ trên đề dễ ngày `day` (0-based): easy_seconds; ngày ngay trước ngày ngắn được short_seconds nếu lớn hơn.

    Ngày trước ngày ngắn quyết định vị trí xuất phát của ngày ngắn (chỗ DAU 2 hơn mình nhiều nhất: Q06 d6 56/49). Thời
    gian phản hồi là tiêu chí cuối nên đổi vài giây ở 2-3 ngày/trận lấy Q. short_seconds = 0: tắt (như cũ).
    """
    steps = config.get("daySteps") or []
    if short_seconds and short_seconds > easy_seconds and 0 <= day < len(steps) - 1:
        if steps[day + 1] < SHORT_NEXT_FRAC * sum(steps) / len(steps):
            return short_seconds
    return easy_seconds


def state_digest(path):
    """Mã băm file trạng thái: máy B ghi vào bài của mình để máy A chỉ nhận bài lập từ đúng trạng thái này."""
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()[:16]


def peer_name(day):
    """Tên file bài của máy B cho ngày `day` (0-based)."""
    return f"day_{day + 1:02d}_seedB.txt"


def peer_warm_name(day):
    """Warm của run máy B thắng ngày `day` (0-based), gửi kèm bài: máy A nạp qua --warm-alt khi bài B được nộp."""
    return f"day_{day + 1:02d}_seedB.warm"


PEER_BEAT = "machine_b.alive"  # máy B ghi lại file này mỗi giây (bộ đếm tăng dần) vào thư mục cpp của máy A
PEER_STALE = 6.0  # giây không thấy nhịp tim đổi thì coi máy B đã chết / mất mạng


class PeerWatch(threading.Thread):
    """Máy A theo dõi nhịp tim máy B: alive() đúng khi nội dung file đổi trong PEER_STALE giây gần nhất.

    So nội dung chứ không so mtime: đồng hồ hai máy có thể lệch, và mtime qua SMB do máy ghi đặt.
    """

    def __init__(self, folder, stale=PEER_STALE, poll=0.5):
        super().__init__(daemon=True)
        self.path, self.stale, self.poll = Path(folder) / PEER_BEAT, stale, poll
        self.last, self.changed, self.first = None, None, True
        self.started_at = time.monotonic()

    def run(self):
        while True:
            try:
                text = self.path.read_text(encoding="utf-8")
            except OSError:
                text = None
            if text and text != self.last:
                # lần đọc đầu chỉ lấy mốc: file sót lại từ lần chạy trước không được tính là máy B sống
                if not self.first:
                    self.changed = time.monotonic()
                self.last = text
            self.first = False
            time.sleep(self.poll)

    def alive(self):
        return self.changed is not None and time.monotonic() - self.changed < self.stale

    def settled(self):
        """Đã theo dõi đủ lâu để kết luận máy B không chạy (chưa đủ thì alive() False chưa chắc là chết)."""
        return self.alive() or time.monotonic() - self.started_at >= self.stale


def read_info(path):
    """Các dòng thông tin của file bài: {'look': (L, D, Q), 'state': mã băm} (thiếu thì không có khoá)."""
    info = {}
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        parts = line.split()
        if len(parts) == 4 and parts[0] == "look":
            info["look"] = tuple(int(x) for x in parts[1:])
        elif len(parts) == 2 and parts[0] == "state":
            info["state"] = parts[1]
    return info


def pair_name(a, b):
    """Tên file khung cho cặp ngày (a, b) đánh số từ 0."""
    return f"pair_{a}_{b}.txt"


def pair_env(config, patrols, threads, fuel=None):
    """Biến môi trường cho pair_study: số luồng; fuel=True thêm ràng buộc xăng hai ngày theo bình (FUELCAP) với
    số xe được tiếp xăng qua đêm = số xe tiếp tế (EXEMPT1).

    Mặc định KHÔNG ràng buộc xăng (đặt HEXUDON_PAIR_FUEL=1 để bật): khung chỉ hướng đường đi (cấm đường, gieo
    lộ trình), solver `day` tự giữ xăng. Đo 25/11, auto2 22 s: m28_q4 có khung không xăng 320/405 và 320/397,
    khung có xăng 319/399, không khung 319; m28_q1 khung không xăng 314 so với không khung 313–317 (hoà)."""
    if fuel is None:
        fuel = os.environ.get("HEXUDON_PAIR_FUEL") == "1"
    env = dict(os.environ, THREADS=str(threads))
    if fuel:
        supply = max(0, len(config["agents"]) - patrols)
        env.update(FUELCAP=str(config["fuelLimits"]), EXEMPT1=str(supply))
    else:
        env.pop("FUELCAP", None)
        env.pop("EXEMPT1", None)
    return env


def pair_files(folder):
    """Các file khung đã có trong thư mục (máy B ghi .tmp rồi đổi tên nên không đọc phải file dở)."""
    folder = Path(folder)
    return sorted(folder.glob("pair_*_*.txt")) + ([folder / "pair.txt"] if (folder / "pair.txt").exists() else [])


def binary_for(config, binary=None):
    """Binary phù hợp kích thước đề: hơn 64 điểm hoặc 64 loại thì dùng bản _big cạnh binary thường."""
    path = Path(binary or DEFAULT_BIN).resolve()
    brands = len({s["brand"] for s in config["spots"]})
    if (len(config["spots"]) > 64 or brands > 64) and not path.stem.endswith("_big"):
        big = path.with_name(path.stem + "_big" + path.suffix)
        if big.exists():
            return big
    return path


def problem_text(config):
    m = config["map"]
    out = [f"{m['height']} {m['width']}"]
    out += [" ".join(map(str, row)) for row in m["cells"]]
    out.append(str(len(config["spots"])))
    out += [f"{s['pos']} {s['brand']} {s['stocks']}" for s in config["spots"]]
    out.append(str(len(config["agents"])))
    out.append(" ".join(map(str, config["agents"])))
    out.append(str(config["fuelLimits"]))
    out.append(str(len(config["daySteps"])))
    out.append(" ".join(map(str, config["daySteps"])))
    out.append(f"{config.get('players', 1) or 1} {config['busyThreshold']} {config['jammedThreshold']}")
    secs = config.get("daySeconds") or [30] * len(config["daySteps"])
    out.append(" ".join(str(int(x)) for x in secs))
    out.append(str(int(config.get("agent_selection_time_limit") or 30)))
    return "\n".join(out) + "\n"


def state_text(state):
    lines = [f"day {state.day}", "kinds " + " ".join(str(a.kind) for a in state.agents)]
    lines += [f"agent {a.pos} {a.fuel}" for a in state.agents]
    lines.append("brands " + " ".join(str(b) for b in sorted(state.brands)))
    roads = sorted(state.traffic.items())
    lines.append(f"traffic {len(roads)}")
    lines += [f"{p} {s}" for p, s in roads]
    history = list(state.road_history or [])
    for label, index in (("stay1", -1), ("stay2", -2)):
        counts = history[index] if len(history) >= -index else {}
        items = sorted((int(p), c) for p, c in counts.items() if c)
        lines.append(f"{label} {len(items)}")
        lines += [f"{p} {c}" for p, c in items]
    return "\n".join(lines) + "\n"


def read_actions(path, cars):
    """Khối lệnh một ngày: mỗi xe một dòng số nguyên; bỏ qua các dòng thông tin (SKIP)."""
    rows = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        text = line.strip()
        if text.split(" ", 1)[0] in SKIP:
            continue
        rows.append([int(x) for x in text.split()] if text else [])
    while rows and len(rows) > cars and not rows[-1]:
        rows.pop()
    if len(rows) != cars:
        raise ValueError(f"solver trả {len(rows)} dòng lệnh, cần {cars}")
    return rows


def write_problem(config, folder):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    problem = folder / "problem.txt"
    problem.write_text(problem_text(config), encoding="utf-8")
    return problem


def pick_kinds(config, budget, folder, binary=None, threads=8):
    """Chọn đội hình bằng `hexudon pick` (mô phỏng nhanh cả trận cho mọi đội hình, xếp theo U, D, Q).

    Trả list kinds hoặc None (lỗi / quá giờ) để client dùng bộ chọn Python.
    """
    problem = write_problem(config, folder)
    cars = len(config["agents"])
    cmd = [str(binary_for(config, binary)), "pick", str(problem), "--budget-ms", str(int(budget * 1000)),
           "--threads", str(threads), "--maxref", "2", "--reps", "2"]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=budget + 2)
    except (subprocess.TimeoutExpired, OSError):
        return None
    for line in reversed(proc.stdout.splitlines()):
        parts = line.split()
        if len(parts) == 2 and parts[0] == "best":
            kinds = [int(c) for c in parts[1].split(",")]
            return kinds if len(kinds) == cars and 0 in kinds else None
    return None


def auto_of(flags):
    """Giá trị --auto trong cờ day (mặc định của DEFAULT_FLAGS khi cờ rỗng, "0" nếu cờ không có --auto)."""
    flags = list(flags) if flags is not None and len(flags) else list(DEFAULT_FLAGS)
    return flags[flags.index("--auto") + 1] if "--auto" in flags[:-1] else "0"


def prepare(config, kinds, folder, binary=None, timeout=8.0, auto=None):
    """Dựng cache phân vùng ngay sau khi chọn xe (`hexudon prep`); lỗi thì bỏ qua (ngày 1 tự tính).

    auto: cùng giá trị --auto với cờ day (auto_of), để quyết định khó/dễ của --auto 2 được tính và lưu sẵn.
    Trả "hard" (đặt trước đường, horizon 2), "easy" hoặc None nếu lỗi. auto=None: theo DEFAULT_FLAGS.
    """
    folder = Path(folder)
    problem = write_problem(config, folder)
    cmd = [str(binary_for(config, binary)), "prep", str(problem), "--kinds", ",".join(map(str, kinds)),
           "--cache", str(folder / "cache.bin"), "--auto", str(auto or auto_of(None))]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except (subprocess.TimeoutExpired, OSError):
        return None
    if proc.returncode != 0:
        return None
    return "hard" if " reserve 1 " in f" {proc.stdout} " else "easy"


def saved_mode(folder):
    """Chế độ easy/hard mà `--auto 2` đã lưu trong <cache>.mode (prep lúc chọn xe hoặc lần `day` trước).

    Dùng khi client chạy lại giữa trận: không có cửa sổ chọn xe nên không gọi prep lại. None nếu chưa có.
    """
    try:
        tag, hard, _ = (Path(folder) / "cache.bin.mode").read_text(encoding="utf-8").split()[:3]
        return ("hard" if hard == "1" else "easy") if tag == "mode" else None
    except (OSError, ValueError):
        return None


def short_pairs(config, kinds, folder, binary=None, timeout=10.0):
    """Các cặp ngày ngắn cần khung (`hexudon pairs`): list (a, b, deadline, patrols), ngày đánh số từ 0.

    deadline: ngày (0-based) mà khung phải có trước khi lập kế hoạch, vì đặt trước đường cần 2 ngày.
    """
    problem = write_problem(config, folder)
    cmd = [str(binary_for(config, binary)), "pairs", str(problem), "--kinds", ",".join(map(str, kinds))]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except (subprocess.TimeoutExpired, OSError):
        return []
    found = []
    for line in proc.stdout.splitlines():
        parts = line.split()
        if len(parts) == 5 and parts[0] == "pair":
            found.append(tuple(int(x) for x in parts[1:]))
    return found


class PairWorker(threading.Thread):
    """Chế độ một máy: tính khung cặp ngày ngắn trong nền trên chính máy thi.

    starts_at(day) -> thời điểm monotonic bắt đầu ngày `day` (0-based). Mỗi cặp chạy pair_study với
    `threads` luồng tới sát hạn chót (trừ margin); cặp không còn ≥ min_seconds thì bỏ. Khung ghi thẳng vào
    thư mục cpp (pair_study ghi .tmp rồi đổi tên), CppSession nạp ở lần gọi day kế tiếp.
    """

    def __init__(self, config, kinds, folder, starts_at, threads, binary=None, pair_binary=None,
                 margin=8.0, min_seconds=45.0, max_seconds=300.0, log=print):
        super().__init__(daemon=True)
        self.config, self.kinds, self.folder = config, kinds, Path(folder)
        self.starts_at, self.threads, self.margin = starts_at, threads, margin
        self.min_seconds, self.max_seconds, self.log = min_seconds, max_seconds, log
        self.binary = binary
        self.pair_binary = Path(pair_binary or DEFAULT_BIN.with_name("pair_study.exe")).resolve()
        self.process = None

    def run(self):
        problem = write_problem(self.config, self.folder)
        pairs = sorted(short_pairs(self.config, self.kinds, self.folder, binary=self.binary), key=lambda p: p[2])
        if not pairs:
            self.log("Một máy: đề không có cặp ngày ngắn; solver dùng toàn bộ luồng.")
            return
        for a, b, deadline, patrols in pairs:
            if (self.folder / pair_name(a, b)).exists():
                # chuyển từ hai máy về một máy giữa trận: máy B đã gửi khung cặp này
                self.log(f"Một máy: khung cặp ngày {a + 1}-{b + 1} đã có (máy B gửi); bỏ qua.")
                continue
            budget = min(self.max_seconds, self.starts_at(deadline) - time.monotonic() - self.margin)
            if budget < self.min_seconds:
                self.log(f"Một máy: cặp ngày {a + 1}-{b + 1} chỉ còn {budget:.0f} s trước hạn chót; bỏ qua.")
                continue
            self.log(f"Một máy: tính khung cặp ngày {a + 1}-{b + 1} trong {budget:.0f} s, {self.threads} luồng.")
            out = self.folder / pair_name(a, b)
            with open(self.folder / (pair_name(a, b) + ".log"), "w", encoding="utf-8") as log:
                self.process = subprocess.Popen([str(self.pair_binary), str(problem), str(patrols), str(a), str(b),
                                                 str(int(budget)), "1", str(out)], stdout=log,
                                                stderr=subprocess.STDOUT,
                                                env=pair_env(self.config, patrols, self.threads))
                try:
                    self.process.wait(timeout=budget + 20)
                except subprocess.TimeoutExpired:
                    self.process.kill()
            text = (self.folder / (pair_name(a, b) + ".log")).read_text(encoding="utf-8", errors="replace")
            if "KHÔNG" in text and out.exists():
                out.unlink()  # khung không khả thi: không để solver nạp
            self.log(f"Một máy: khung cặp ngày {a + 1}-{b + 1} {'đã có' if out.exists() else 'không khả thi'}.")


class CppSession:
    """Chạy `hexudon day` trong nền; result() đợi kết quả, choose(submitted) cho live.py."""

    def __init__(self, config, board, state, budget, folder, binary=None, threads=8, flags=None,
                 keep_traffic=True, peer_dir=None, peer_wait=True):
        self.board, self.state, self.keep_traffic = board, state, keep_traffic
        self.folder = Path(folder)
        self.peer_dir = Path(peer_dir) if peer_dir else None
        self.peer_wait = peer_wait  # False (máy B không có nhịp tim): chỉ nhận bài B nếu đã có sẵn, không chờ
        problem = write_problem(config, self.folder)
        day = state.day
        self.state_path = self.folder / f"state_{day + 1:02d}.txt"
        self.out_path = self.folder / f"cpp_{day + 1:02d}.txt"
        # ghi .tmp rồi đổi tên: máy B (portfolio) đọc file này qua thư mục chia sẻ, không được thấy file dở
        tmp = self.state_path.with_suffix(".tmp")
        tmp.write_text(state_text(state), encoding="utf-8")
        os.replace(tmp, self.state_path)
        if self.out_path.exists():
            self.out_path.unlink()
        self.started, self.budget = time.time(), budget
        self.until = self.started + budget + 1.0
        flags = list(DEFAULT_FLAGS if flags is None or not len(flags) else flags)
        cmd = [str(binary_for(config, binary)), "day", str(problem), str(self.state_path), str(self.out_path),
               "--budget-ms", str(int(budget * 1000)), "--threads", str(threads),
               "--cache", str(self.folder / "cache.bin"), "--warm", str(self.folder / "warm.txt"), *flags]
        # Khung cặp ngày ngắn do máy B ghi vào thư mục này (pair_<a>_<b>.txt, đổi tên từ .tmp): truyền
        # mọi file đã có; solver bỏ khung hỏng hoặc chồng ngày.
        frames = pair_files(self.folder)
        if frames:
            cmd += ["--pair-wait", ",".join(str(f) for f in frames)]
        # Hai máy: hôm qua nộp bài máy B thì warm.txt của A không khớp trạng thái (warm 0, mất carry và chuỗi
        # --chain); solver thử thêm warm của run B thắng hôm qua (tự kiểm khớp, lệch thì bỏ). Exe cũ bỏ qua cờ này.
        alt = self.peer_dir / peer_warm_name(day - 1) if self.peer_dir is not None and day >= 1 else None
        if alt is not None and alt.exists():
            cmd += ["--warm-alt", str(alt)]
        self.log = open(self.folder / f"cpp_{day + 1:02d}.log", "w", encoding="utf-8")
        self.process = subprocess.Popen(cmd, stdout=self.log, stderr=subprocess.STDOUT)
        self.actions, self.done = None, False

    def result(self):
        """Đợi solver tới hạn; trả lệnh ngày (đã kiểm tra hợp lệ) hoặc None."""
        if self.done:
            return self.actions
        self.done = True
        try:
            self.process.wait(timeout=max(0.0, self.until - time.time()))
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait()
        finally:
            self.log.close()
        # Hết giờ hoặc lỗi giữa chừng: solver có thể đã ghi bài sớm (anytime, đổi tên nguyên tử) -> vẫn dùng,
        # simulate_day bên dưới kiểm tra lại. Không có file thì mới mất ngày.
        if not self.out_path.exists():
            return None
        actions = read_actions(self.out_path, len(self.state.agents))
        checked = simulate_day(self.board, self.state, actions, self.board.day_steps[self.state.day])
        self.actions = actions if checked.valid else None
        return self.actions

    def peer(self):
        """Bài máy B cho đúng trạng thái hôm nay (portfolio theo ngày): (actions, look) hoặc None.

        Chờ tối đa tới lúc máy A định xong (bắt đầu + ngân sách); máy B dừng trước đó (đề dễ: easy_seconds - 1,2 s;
        đề khó: ~4 s trước hạn ngày), chưa có file thì thôi. Bỏ bài lập từ trạng thái khác
        (mã băm không khớp), sai số dòng hoặc không hợp lệ theo simulator.
        """
        if self.peer_dir is None:
            return None
        path = self.peer_dir / peer_name(self.state.day)
        # Solver máy A có thể dừng sớm (kế hoạch hội tụ) trước khi bài máy B tới; máy B nhắm xong trước hết ngân
        # sách của A, nên chờ bài B tới đúng lúc A định xong (đề dễ: ~6 s), không quá. Đề khó A chạy hết ngân sách.
        wait_until = self.started + self.budget - 0.2 if self.peer_wait else 0.0
        while not path.exists() and time.time() < wait_until:
            time.sleep(0.05)
        try:
            info = read_info(path)
            if info.get("state") != state_digest(self.state_path):
                return None
            actions = read_actions(path, len(self.state.agents))
        except (OSError, ValueError):
            return None
        checked = simulate_day(self.board, self.state, actions, self.board.day_steps[self.state.day])
        return (actions, info.get("look")) if checked.valid else None

    def best(self):
        """Bài C++ tốt hơn giữa máy A và máy B: (actions, nguồn 'A'/'B', giá trị B hoặc None).

        Xếp theo (U, D) sau hôm nay; hoà thì theo D, Q cộng dồn của nhánh beam (dòng look) khi hai bên nhìn
        trước cùng số ngày, sau đó theo Q hôm nay. Bài máy A không có thì dùng bài máy B.
        """
        own = self.result()
        steps = self.board.day_steps[self.state.day]

        def key(actions, look, other_look):
            r = simulate_day(self.board, self.state, actions, steps).state
            same = look is not None and other_look is not None and look[0] == other_look[0] and look[0] > 0
            same = same and os.environ.get("HEXUDON_PICK") != "today"  # đo: chỉ xét loại/suất hôm nay
            return (len(r.brands), r.daily_sum) + ((look[1], look[2]) if same else ()) + (r.portions,)

        try:  # lỗi bất ngờ ở phần máy B không được làm mất bài của máy A
            theirs = self.peer()
            if theirs is None:
                return own, "A", None
            peer_key = key(theirs[0], theirs[1], self.look())
            if own is None:
                return theirs[0], "B", list(peer_key)
            own_key = key(own, self.look(), theirs[1])
        except Exception:
            return own, "A", None
        return (theirs[0], "B", list(peer_key)) if peer_key > own_key else (own, "A", list(peer_key))

    def look(self):
        try:
            return read_info(self.out_path).get("look")
        except OSError:
            return None

    def choose(self, submitted):
        """Bài C++ (máy A hoặc máy B) nếu hôm nay không kém bài đã nộp ở (U, D).

        C++ chọn theo nhiều ngày phía trước (beam, giữ đường cho ngày ngắn) nên có thể chấp nhận ít suất
        hơn hôm nay; chỉ chặn khi nó mất loại so với bài nhanh, vì U, D xếp trên Q.
        """
        actions, source, peer_value = self.best()
        info = {"submitted_value": None, "best_value": None, "weights": "cpp",
                "returncode": self.process.returncode, "source": source, "peer_value": peer_value}
        if actions is None:
            return None, info
        steps = self.board.day_steps[self.state.day]
        base = simulate_day(self.board, self.state, submitted, steps)
        mine = simulate_day(self.board, self.state, actions, steps)
        today = lambda r: (len(r.state.brands), r.state.daily_sum, r.state.portions)
        info.update(submitted_value=today(base) if base.valid else None, best_value=today(mine))
        if base.valid and today(mine)[:2] < today(base)[:2]:
            return None, info
        if base.valid and actions == submitted:
            return None, info
        return actions, info
