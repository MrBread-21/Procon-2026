"""Chạy tự động một trận trên API website Việt Nam, không đặt lại trận."""

import argparse
from collections import Counter
import dataclasses
from functools import partial
import os
import hashlib
import json
from pathlib import Path
import re
import time
from urllib.error import URLError

from .live_api import APIError, GAME_ID, LiveAPI, env_values, resolve_game_id
from .live_storage import cleanup_run, clear_solver_files, run_lock, write_json
from .model import Agent, Board, State
from .planner import plan_day
from .simulator import simulate_day
from .team_selection import select_types
from .tour import plan_key, reaches_bound, warm_up
from .cpp_bridge import (DEFAULT_FLAGS, PIPE_MARK, CppSession, PairWorker, PeerWatch, auto_of, binary_for,
                         pick_kinds, prepare, saved_mode, state_text)


ROOT = Path(__file__).resolve().parents[2]
ENDPOINTS = {'practice': '/api/game/practice/actions', 'timed': '/api/game/actions'}
PRACTICE_PAIR_SECONDS = 240.0  # Practice một máy (--single-machine): giây tính khung mỗi cặp ngày ngắn trước ngày 1
CPP_MARGIN = 2.0  # giây trước hạn ngày mà solver C++ phải xong (chờ tiến trình + simulate + POST; máy chủ thi qua LAN)
EARLY_MIN = 2.0  # cửa sổ chọn xe còn ít hơn chừng này giây sau prep thì không chạy sớm solver ngày 1
PIPE_LEAD = 0.8  # giải trước: solver ngày sau phải xong trước lúc ngày đó mở chừng này giây
PIPE_MIN = 4.0  # còn ít hơn chừng này giây thì không giải trước ngày sau (ngày đó chạy như cũ); Q gần như không đổi từ 8 s tới 28 s
STALE_Q = 1  # giải trước, trạng thái thật lệch dự đoán (xe đội khác): vẫn nộp bài giải trước nếu hợp lệ, không mất loại và
             # số suất hôm nay không kém dự đoán quá chừng này (không thì giải lại như cũ, thời gian phản hồi gần cả ngày)


def detect_mode(requested, game_id, remote, day_info=None):
    if requested != 'auto':
        return requested
    if ':' in game_id:
        return 'practice'
    # Practice có thể trả đồng hồ bằng 0 do cấu hình thời gian gốc đã cũ.
    # Chỉ xác nhận khi API ngày ghi rõ không có hạn, không suy từ số 0 đơn lẻ.
    if (day_info is not None and 'endsAt' in day_info
            and day_info['endsAt'] is None
            and remote.get('day_deadline_in') in (None, 0)):
        return 'practice'
    if remote.get('day_deadline_in') == 0:
        raise ValueError('Máy chủ trả đồng hồ bằng 0, chưa xác định được Practice hay trận đã hết hạn. '
                         'Nếu đây là Practice tự luyện, chạy lại cùng lệnh và thêm --mode practice; '
                         'nếu là trận tính giờ, thêm --mode timed. Không cần reset.')
    if remote.get('day_deadline_in') is not None or remote.get('selection_deadline_in') is not None:
        return 'timed'
    if remote.get('status') in ('running', 'playing', 'in_progress') and 'day_deadline_in' in remote:
        return 'practice'
    raise ValueError('Chưa phân biệt được loại trận; dùng --mode timed hoặc --mode practice.')


def start_key(state):
    """Trạng thái đầu ngày để so phiên chạy sớm với máy chủ: máy chủ liệt kê mọi ô đường (cả ô trạng thái 0),
    State.initial thì không; ô 0 với solver như không ghi, nên bỏ đi trước khi so."""
    return state_text(dataclasses.replace(state, traffic={p: s for p, s in state.traffic.items() if s}))


def key_diff(expected, actual):
    """Các phần khác nhau giữa hai start_key (xe, loại, đường, lượt dừng), để ghi log khi dự đoán sai."""
    left, right = expected.splitlines(), actual.splitlines()
    differ = Counter()
    for a, b in zip(left, right):
        if a != b:
            head = a.split(' ', 1)[0]
            differ[head if head in ('agent', 'brands', 'traffic', 'stay1', 'stay2', 'day', 'kinds') else 'ô đường'] += 1
    if len(left) != len(right):
        differ['số dòng'] += 1
    return ', '.join(f'{k} {v}' for k, v in differ.items()) or 'không rõ'


def plays_easy(config, cpp_mode, flags):
    """Solver chơi kiểu dễ (horizon 1, không đặt trước đường): prep xếp dễ, hoặc đề khó nhưng --multi-easy (số đội đủ
    nhiều) hay --hard-busy-max (busy × players lớn) chuyển sang chơi dễ, theo đúng quy tắc trong hexudon.cpp."""
    if cpp_mode == 'easy':
        return True
    if cpp_mode != 'hard':
        return False
    flags = list(flags or DEFAULT_FLAGS)
    value = lambda name, default: int(flags[flags.index(name) + 1]) if name in flags[:-1] else default
    players = config.get('players') or 1
    busy = config.get('busyThreshold') or 0
    multi, cap = value('--multi-easy', 0), value('--hard-busy-max', -1)
    return (multi > 0 and players >= multi) or (cap >= 0 and busy * players > cap)


def same_effect(board, predicted, actual, actions):
    """Bài lập từ trạng thái dự đoán chạy trên trạng thái thật cho đúng kết quả trong ngày (xe, xăng, loại, suất,
    lượt dừng): trạng thái chỉ khác ở ô đường mà bài không đi qua (thường do đội khác làm tắc), nên vẫn nộp được."""
    if (actions is None or [(a.kind, a.pos, a.fuel) for a in predicted.agents]
            != [(a.kind, a.pos, a.fuel) for a in actual.agents] or set(predicted.brands) != set(actual.brands)):
        return False
    steps = board.day_steps[actual.day]
    a, b = simulate_day(board, predicted, actions, steps), simulate_day(board, actual, actions, steps)
    if not (a.valid and b.valid):
        return False
    return ([(x.pos, x.fuel) for x in a.state.agents] == [(x.pos, x.fuel) for x in b.state.agents]
            and a.state.brands == b.state.brands
            and a.state.daily_sum - predicted.daily_sum == b.state.daily_sum - actual.daily_sum
            and a.state.portions - predicted.portions == b.state.portions - actual.portions
            and a.state.road_history[-1:] == b.state.road_history[-1:])


def retime(board, state, actions, steps):
    """Nắn bài cho đúng `steps` bước theo đường của `state`: đường thật đông hơn dự đoán thì xe đi chậm hơn nên bỏ các
    lệnh không còn kịp cuối ngày; thông hơn thì đợi thêm ở cuối. Lộ trình giữ nguyên; trả bài mới (có thể vẫn không hợp
    lệ vì xăng, phải simulate lại)."""
    out = []
    for car, commands in enumerate(actions):
        pos, total, fixed = state.agents[car].pos, 0, []
        for command in commands:
            if command < 0:
                wait = min(-command, steps - total)
                if wait > 0:
                    fixed.append(-wait)
                    total += wait
            else:
                cost = board.cost(pos, state.traffic)[0]
                if total + cost > steps:
                    break
                fixed.append(command)
                total += cost
                pos = board.neighbor(pos, command)
            if total >= steps:
                break
        if total < steps:
            if fixed and fixed[-1] < 0:
                fixed[-1] -= steps - total
            else:
                fixed.append(total - steps)
        out.append(fixed)
    return out


def own_traffic(board, history, players):
    """Trạng thái đường chỉ do xe đội mình: lượt dừng các ngày trong `history` chia cho players, như máy chủ."""
    total = Counter()
    for counts in history:
        for p, c in counts.items():
            total[int(p)] += c
    return lambda p: (2 if total[p]/players >= board.jammed_threshold else
                      1 if total[p]/players >= board.busy_threshold else 0)


def predict_next(board, config, state, actions, day):
    """Trạng thái đầu ngày sau nếu máy chủ áp dụng `actions`. Đường tính như máy chủ: lượt dừng hai ngày gần nhất chia
    cho players của đề. Lượt của đội khác không biết trước: ô nào hôm nay máy chủ báo đông/tắc hơn mức xe mình gây ra
    (trận nhiều đội) thì coi ngày sau vẫn ít nhất như vậy, vì đội khác thường đi lại các tuyến cũ. Sai thì lúc ngày mới
    mở bài giải trước được thử lại trên trạng thái thật (fast_next)."""
    nxt = simulate_day(board, state, actions, board.day_steps[day]).state
    players = config.get('players') or 1
    mine_now, mine_next = own_traffic(board, state.road_history, players), own_traffic(board, nxt.road_history, players)
    others = {p: s for p, s in state.traffic.items() if s > mine_now(p)}
    nxt.traffic = {p: max(mine_next(p), others.get(p, 0)) for p in nxt.traffic}
    return nxt


def authoritative_state(board, raw, own, journal):
    day = raw['day']
    if not 0 <= day < len(board.day_steps):
        raise ValueError('Ngày hiện tại nằm ngoài cấu hình trận.')
    if len(raw['agents']) != len(board.starts) or 'traffics' not in raw:
        raise ValueError('Máy chủ thiếu danh sách xe hoặc trạng thái đường.')
    agents = []
    for a in raw['agents']:
        if (a['kind'] not in (0, 1) or not 0 <= a['pos'] < board.width * board.height
                or board.terrain(a['pos']) == 3 or not 0 <= a['fuel'] <= board.fuel_limit):
            raise ValueError('Máy chủ trả trạng thái xe không hợp lệ.')
        agents.append(Agent(a['kind'], a['pos'], a['fuel']))
    traffic = {}
    for road in raw['traffics']:
        p, status = road['pos'], road['status']
        if (not 0 <= p < board.width * board.height or board.terrain(p) != 1
                or status not in (0, 1, 2) or p in traffic):
            raise ValueError('Máy chủ trả trạng thái đường không hợp lệ.')
        traffic[p] = status
    known = own.get('distinct_types')
    if known is None:
        known = journal.get('brands')
        if day > 0 and known is None:
            raise ValueError('Thiếu lịch sử loại udon; không tự giả định chưa thu loại nào.')
    state = State(agents, traffic, set(known or []),
                  own.get('cumulative_daily_types', journal.get('daily_sum', 0)),
                  own.get('total_servings', 0), journal.get('road_history', []), day)
    return state


def predict(board, state, algorithm, seconds, workers=1, seed=0, parallel_objective="lookahead"):
    if algorithm == 'cpp':
        # Solver C++ chạy qua CppSession; khi được gọi trực tiếp (dự phòng) thì dùng tour Python.
        algorithm = 'tour'
    plan = plan_day(board, state, board.day_steps[state.day], algorithm, seconds, workers=workers,
                    seed=seed, parallel_objective=parallel_objective)
    return plan.actions, {'algorithm': algorithm, 'fallback': plan.fallback,
                          'searches': plan.searches, 'parallel': plan.details}


class MatchRunner:
    def __init__(self, api, game_id, folder, algorithm='greedy', mode='auto',
                 seconds=20., reserve=4., selection_seconds=8., roles='auto', kinds=None,
                 poll=1., dry_run=False, inspect=False, max_days=None, clock=time,
                 predictor=predict, team_id=None, resubmit=True, workers=1, seed=0, wait_open=False,
                 parallel_objective="lookahead", cpp=None):
        self.api, self.game_id, self.folder = api, game_id, Path(folder)
        self.team_id = str(team_id or api.team_id or '')
        if not self.team_id:
            raise ValueError('Không đọc được ID đội từ token; cần --team.')
        self.algorithm, self.mode, self.seconds, self.reserve = algorithm, mode, seconds, reserve
        self.selection_seconds, self.roles, self.kinds = selection_seconds, roles, kinds
        self.poll, self.dry_run, self.inspect = poll, dry_run, inspect
        self.max_days, self.clock, self.predictor = max_days, clock, predictor
        # seconds/selection_seconds = None: lấy theo daySeconds/agent_selection_time_limit của config.
        self.resubmit, self.config = resubmit, {}
        # session: phiên solver C++ đang chạy cho ngày hiện tại (bài nộp lại lấy từ đây).
        self.workers, self.session = workers, None
        self.seed, self.parallel_objective = seed, parallel_objective
        # cpp: {'bin', 'threads', 'flags'} cho --algorithm cpp (solver C++ chạy song song với bài nộp nhanh).
        self.cpp = cpp or {}
        self.wait_open, self._wait_said = wait_open, False
        self.folder.mkdir(parents=True, exist_ok=True)
        self.checkpoint = self.folder/('preview_checkpoint.json' if dry_run else 'checkpoint.json')
        if self.checkpoint.exists():
            self.journal = json.loads(self.checkpoint.read_text(encoding='utf-8'))
        else:
            # lượt mới: file solver của lượt cũ cùng ID (Mock) làm máy B nhảy sai ngày và nạp cache sai đội hình
            self.journal = {'submitted': {}}
            if not dry_run and not inspect:
                clear_solver_files(self.folder)
        identity = [game_id.split(':')[0], self.team_id]
        if self.journal.get('identity', identity) != identity:
            raise ValueError('Thư mục checkpoint thuộc trận hoặc đội khác.')
        self.journal['identity'] = identity

    def save(self):
        write_json(self.checkpoint, self.journal)

    def request(self, method, endpoint, body=None, deadline=None):
        for attempt in range(3 if method=='GET' else 1):
            timeout = self.api.timeout
            if deadline is not None:
                timeout = min(timeout, deadline-self.clock.monotonic())
                if timeout <= .05:
                    raise TimeoutError('Đã hết thời gian gửi request của ngày này.')
            try:
                return self.api.request(method, endpoint, game_id=self.game_id if method=='GET' else None,
                                        body=body, timeout=timeout)
            except APIError as error:
                if method!='GET' or error.status not in (429,500,502,503,504) or attempt==2:
                    raise
            except (URLError,TimeoutError,OSError):
                if method!='GET' or attempt==2:
                    raise
            self.clock.sleep(self.poll)

    def check_token(self, config):
        """Dừng trước khi chọn vai trò nếu token sẽ hết hạn trước khi trận kết thúc."""
        expires = getattr(self.api, 'expires_at', None)
        if expires is None:
            return
        left = expires-time.time()
        need = sum(config.get('daySeconds') or [30.]*len(config.get('daySteps', [])))
        need += (config.get('agent_selection_time_limit') or 30.)+300
        if left <= 0:
            raise ValueError('Token đã hết hạn; lấy token mới vào HEXUDON_TOKEN trong .env.')
        if left < need:
            raise ValueError(f'Token còn {left/60:.0f} phút, trận cần khoảng {need/60:.0f} phút; '
                             'lấy token mới trước khi chạy.')
        print(f'Token còn hạn {left/3600:.1f} giờ.', flush=True)

    def safe_predict(self, board, state, budget, deadline):
        """Planner lỗi bất ngờ thì dùng Greedy với phần thời gian còn lại, không bỏ trống ngày."""
        try:
            return self.predictor(board, state, self.algorithm, budget)
        except Exception as error:
            print(f'Planner lỗi ({type(error).__name__}: {error}); dùng Greedy.', flush=True)
            left = budget if deadline is None else max(.05, deadline-self.clock.monotonic()-self.reserve)
            plan = plan_day(board, state, board.day_steps[state.day], 'greedy', min(left, 2.))
            return plan.actions, {'algorithm': 'greedy', 'fallback_from': self.algorithm,
                                  'error': f'{type(error).__name__}: {error}'[:200]}

    def wait_next_day(self, remaining, started):
        """Ngủ tới khoảng 0,3 giây trước khi hết ngày rồi hỏi mỗi 0,1 giây; không rõ hạn thì chờ poll."""
        if remaining is None:
            self.clock.sleep(self.poll)
            return
        left = started+remaining-self.clock.monotonic()
        self.clock.sleep(min(max(left-.3, .1), 5.) if left > .4 else .1)

    def day_budget(self, day, deadline):
        """Giây lập kế hoạch: thời hạn ngày theo config trừ dự phòng, không vượt hạn máy chủ."""
        budget = self.seconds
        if budget is None:
            limits = self.config.get('daySeconds') or []
            base = limits[day] if day < len(limits) and limits[day] else 30.
            budget = max(.5, base-self.reserve)
        if deadline is not None:
            budget = min(budget, max(0, deadline-self.clock.monotonic()-self.reserve))
        return budget

    def peer_folder(self):
        peer = self.cpp.get('peer_dir')
        return None if not peer else (self.folder/'cpp' if peer == 'cpp' else Path(peer))

    def peer_watch(self):
        """Hai máy (--peer-dir): bộ theo dõi nhịp tim máy B (tạo và chạy ở lần gọi đầu); None nếu một máy."""
        if self.algorithm != 'cpp' or self.peer_folder() is None:
            return None
        if getattr(self, '_peer_watch', None) is None:
            self._peer_watch = PeerWatch(self.peer_folder())
            self._peer_watch.start()
        return self._peer_watch

    def start_pair_worker(self, kinds, starts_at, why):
        """Một máy (hoặc máy B mất): tính khung cặp ngày ngắn trong nền bằng một nửa số luồng C++."""
        print(why, flush=True)
        self.pair_threads = max(1, self.cpp.get('threads', 8)//2)
        self.pair_worker = PairWorker(self.config, kinds, self.folder/'cpp', starts_at, self.pair_threads,
                                      binary=self.cpp.get('bin'), log=lambda m: print(m, flush=True))
        self.pair_worker.start()

    def peer_check(self, day, deadline):
        """Đầu mỗi ngày (hai máy): máy B còn nhịp tim không. Mất khi trận tính giờ đang chạy thì máy A tự tính
        khung cặp ngày còn lại (về chế độ một máy) và thôi chờ bài B. Trả True nếu nên chờ bài máy B."""
        watch = self.peer_watch()
        if watch is None:
            return False
        alive = watch.alive()
        if alive != getattr(self, '_peer_alive', None) and watch.settled():
            print(f'Ngày {day+1}: ' + ('máy B đang chạy (có nhịp tim).' if alive else
                  'KHÔNG thấy nhịp tim máy B, máy A chạy như một máy.'), flush=True)
            self._peer_alive = alive
        if (not alive and watch.settled() and deadline is not None and not self.cpp.get('single')
                and getattr(self, 'pair_worker', None) is None and 'types' in self.journal):
            seconds = self.config.get('daySeconds') or [30.]*len(self.config['daySteps'])
            today_end = deadline
            self.start_pair_worker(self.journal['types'], lambda d: today_end + sum(seconds[day+1:d]),
                                   f'Ngày {day+1}: máy B mất, máy A tự tính khung cặp ngày ngắn còn lại.')
        return alive

    def select(self, board, remote, started):
        self.peer_watch()  # bắt đầu theo dõi nhịp tim máy B ngay từ cửa sổ chọn xe
        limit = remote.get('selection_deadline_in')
        deadline = started+limit if limit is not None else None
        budget = self.selection_seconds
        if budget is None:
            budget = max(1., (self.config.get('agent_selection_time_limit') or 30.)-self.reserve)
        if deadline is not None:
            budget = min(budget, max(0, deadline-self.clock.monotonic()-self.reserve))
        if self.kinds is not None:
            kinds = self.kinds
        elif self.roles == 'all-patrol':
            kinds = [0]*len(board.starts)
        elif self.roles == 'last-supply':
            kinds = [0]*(len(board.starts)-1)+[1]
        else:
            kinds = None
            if self.algorithm == 'cpp':
                # C++ chỉ dùng hơn nửa ngân sách; phần còn lại để dự phòng bằng Python và gửi đội hình.
                kinds = pick_kinds(self.config, max(1., budget*.55), self.folder/'cpp', binary=self.cpp.get('bin'),
                                   threads=self.cpp.get('threads', 8))
                if kinds is None:
                    print('Solver C++ không chọn được đội hình; dùng bộ chọn Python.', flush=True)
                    if deadline is not None:
                        budget = max(0., deadline-self.clock.monotonic()-self.reserve)
                    budget = budget*.7
                    if budget < 1.:
                        # Không kịp chạy bộ chọn: một xe tiếp tế ở vị trí đầu (an toàn hơn toàn tuần tra).
                        kinds = [int(i == 0) for i in range(len(board.starts))] if len(board.starts) > 1 else [0]
            if kinds is None:
                strategy = 'tour' if self.algorithm == 'cpp' else (
                    self.algorithm if self.algorithm in ('lookahead', 'tour') else 'greedy')
                kinds, _, _ = select_types(board, budget, strategy, workers=max(1, self.workers))
        State.initial(board, kinds)
        if 0 not in kinds:
            raise ValueError('Đội hình cần ít nhất một xe tuần tra.')
        write_json(self.folder/'types.json', kinds)
        print('Vai trò đã chọn (0 tuần tra, 1 tiếp tế):', kinds, flush=True)
        if self.dry_run:
            return
        self.request('POST', '/api/game/agent-types', {'game_id': self.game_id, 'types': kinds}, deadline)
        self.journal['types'] = kinds
        self.save()
        if self.algorithm == 'cpp':
            # Dựng cache phân vùng trong phần còn lại của cửa sổ chọn xe (ngày 1 đỡ tốn thời gian).
            left = 8. if deadline is None else max(0., deadline-self.clock.monotonic()-1.)
            self.cpp_mode = prepare(self.config, kinds, self.folder/'cpp', binary=self.cpp.get('bin'),
                                    timeout=min(8., left), auto=auto_of(self.cpp.get('flags'))) if left > 2. else None
            if self.cpp_mode:
                print(f'Solver C++ đã dựng cache phân vùng (chế độ {self.cpp_mode}).', flush=True)
            watch = self.peer_watch()
            peer_missing = watch is not None and not watch.alive()
            remote_deadline = deadline
            if deadline is None and self.cpp.get('single') and self.cpp.get('practice_selection'):
                # Practice một máy giả lập giờ thi: cửa sổ chọn xe S giây rồi mỗi ngày theo daySeconds.
                deadline = started + self.cpp['practice_selection']
            if (self.cpp.get('single') or peer_missing) and deadline is not None:
                # Chế độ một máy: tính khung cặp ngày ngắn trong nền bằng một nửa số luồng; day dùng nửa còn
                # lại cho tới khi khung xong (hoặc không có cặp nào thì dùng toàn bộ ngay). Hai máy mà chưa thấy
                # nhịp tim máy B lúc chọn xe xong cũng vậy: không để đề khó thiếu khung (mất D) vì máy B hỏng.
                seconds = self.config.get('daySeconds') or [30.]*len(board.day_steps)
                opening = deadline
                self.start_pair_worker(kinds, lambda d: opening + sum(seconds[:d]),
                                       'Một máy: tính khung cặp ngày ngắn trong nền.' if self.cpp.get('single') else
                                       'KHÔNG thấy nhịp tim máy B lúc chọn xe xong, máy A tự tính khung (một máy); '
                                       'vẫn nhận bài máy B nếu nó chạy lại.')
            elif self.cpp.get('single') and deadline is None:
                # Practice không có hạn ngày: tính khung mọi cặp ngày ngắn trước ngày 1 bằng toàn bộ luồng (đúng
                # việc máy B làm khi thi), rồi mới chơi. Mỗi cặp tối đa PRACTICE_PAIR_SECONDS.
                start = time.monotonic() + PRACTICE_PAIR_SECONDS + 8.
                worker = PairWorker(self.config, kinds, self.folder/'cpp', lambda day: start,
                                    self.cpp.get('threads', 8), binary=self.cpp.get('bin'),
                                    log=lambda m: print(m, flush=True))
                worker.run()
            if deadline is not None and self.cpp.get('early', True):
                self.start_early(board, kinds, deadline, remote, practice=remote_deadline is None)
            elif (deadline is None and self.cpp.get('practice_selection') and not self.cpp.get('single')
                  and self.cpp.get('early', True)):
                # Practice không có cửa sổ chọn xe: giữ đúng như khi thi (agent_selection_time_limit, 30 s) để máy B
                # (--practice-lead cùng giá trị) có đủ giờ tính khung cặp ngày như khi thi, và solver ngày 1 chạy
                # sớm trong đó như trận tính giờ.
                self.start_early(board, kinds, started + self.cpp['practice_selection'], remote, practice=True)

    def wait_for_round(self, status, day, own):
        """--wait-open (Mock, thử lệnh thi): bật lệnh lúc nào cũng được. Lượt mới mà câu đang chạy vòng của người khác
        hoặc vòng cũ đã xong thì chờ tới khi vòng mới mở chọn xe, không vào trễ hay in kết quả cũ rồi thoát. Checkpoint
        của vòng trước cùng ID (ngày lùi lại, hoặc đã có bài mà câu lại về chọn xe) thì bỏ. Đang chơi dở vòng của mình
        (đã chọn xe, có checkpoint) thì chơi tiếp như thường. Trả True nếu còn phải chờ."""
        stale = (('last_seen_day' in self.journal and day < self.journal['last_seen_day'])
                 or (status == 'selecting_agents' and not own.get('types_selected') and bool(self.journal['submitted'])))
        if stale:
            self.journal = {'submitted': {}, 'identity': self.journal.get('identity')}
            clear_solver_files(self.folder)
            self.save()
            print('Bỏ checkpoint của vòng trước, chờ vòng mới.', flush=True)
        fresh = not self.journal['submitted'] and 'types' not in self.journal
        # máy chủ ghi types_selected cho cả đội lỡ chọn xe (kèm missed_selection): chỉ tính là vòng của mình khi đã tự chọn
        ours = (status not in ('finished', 'ended', 'completed') and own.get('types_selected')
                and not own.get('missed_selection'))
        if fresh and status != 'selecting_agents' and not ours:
            if not self._wait_said:
                print(f'Chờ vòng mới mở chọn xe (câu đang {status}, ngày {day}).', flush=True)
                self._wait_said = True
            return True
        if self._wait_said:
            print('Vòng mới đã mở chọn xe, vào trận.', flush=True)
            self._wait_said = False
        return False

    def run(self):
        config, board, completed, last_notice = None, None, 0, None
        while True:
            started = self.clock.monotonic()
            remote = self.request('GET', '/api/game/state')
            own = remote.get('teams', {}).get(self.team_id)
            if own is None:
                raise ValueError('Đội trong token chưa tham gia trận này hoặc --team không khớp.')
            # Chỉ lưu thông tin đội mình, không lưu bài nộp hay trạng thái riêng của đội khác.
            write_json(self.folder/'server_state.json', {k:v for k,v in remote.items() if k!='teams'} | {'team': own})
            status, day = remote['status'], remote.get('day', 0)
            if self.wait_open and self.wait_for_round(status, day, own):
                self.clock.sleep(1.)
                continue
            notice = status, day
            if notice != last_notice:
                print(f'Trạng thái: {status}; ngày API: {day}.', flush=True)
                last_notice = notice
            if 'last_seen_day' in self.journal and day < self.journal['last_seen_day']:
                raise ValueError('Trận đã lùi ngày hoặc được reset. Hãy dùng --run-dir mới; script không tự reset.')
            self.journal['last_seen_day'] = day
            for previous_day, previous in self.journal['submitted'].items():
                if int(previous_day)<day and previous['status']=='pending':
                    previous['status'] = 'advanced'
                    previous['acknowledgement'] = 'server_day_advanced_after_uncertain_response'
            if status in ('finished','ended','completed') and not self.inspect:
                result = self.request('GET', '/api/game/result')
                detail = result.get('detail', {}).get(self.team_id)
                write_json(self.folder/'result.json', detail if detail is not None else {'status': status})
                print('Trận đã kết thúc. Kết quả đội mình:', detail, flush=True)
                self.save()
                return True
            if config is None:
                try:
                    config = self.request('GET', '/api/game/config')
                except APIError as error:
                    if error.status != 409:
                        raise
                    self.clock.sleep(self.poll)
                    continue
                board = Board.from_dict(config)
                self.config = config
                digest = hashlib.sha256(json.dumps(config, sort_keys=True).encode()).hexdigest()
                if self.journal.get('config_sha256', digest) != digest:
                    raise ValueError('Cấu hình trận đã đổi; cần dùng --run-dir mới.')
                self.journal['config_sha256'] = digest
                write_json(self.folder/'config.json', config)
                self.check_token(config)
                if self.algorithm=='tour' and self.workers>1 and not self.inspect:
                    warm_up(self.workers)
            if self.inspect:
                print(f'Đã đọc cấu hình {board.width}×{board.height}, {len(board.day_steps)} ngày; không gửi bài.', flush=True)
                return
            if not own.get('types_selected') and not own.get('missed_selection'):
                if self.journal['submitted']:
                    raise ValueError('Trận đã trở lại bước chọn vai trò; dùng --run-dir mới sau khi reset thủ công.')
                if (remote.get('selection_opens_in') or 0) > 0:
                    self.clock.sleep(self.poll)
                    continue
                try:
                    self.select(board, remote, started)
                except APIError as error:
                    if error.status != 409:
                        raise
                    self.clock.sleep(self.poll)
                if self.dry_run:
                    return
                continue
            if status not in ('running','playing','in_progress'):
                selection_left = remote.get('selection_deadline_in')
                if (selection_left is not None and own.get('types_selected')
                        and self.fast_next(board, -1, started + selection_left)):
                    continue
                self.clock.sleep(self.poll)
                continue
            remaining = remote.get('day_deadline_in')
            done = self.journal['submitted'].get(str(day))
            if done and done['status']=='accepted' and done.get('stage')!='quick':
                # Đã nộp xong ngày này: ngủ tới sát giờ chuyển ngày rồi hỏi dày (thời gian phản hồi
                # tính từ lúc ngày mới mở), không lấy lại /day và không hỏi máy chủ liên tục.
                if remaining is not None and self.fast_next(board, day, started+remaining):
                    continue
                self.wait_next_day(remaining, started)
                continue
            fetch_deadline = started+remaining if remaining is not None and remaining > 0 else None
            fetch_started = self.clock.monotonic()
            try:
                raw = self.request('GET', '/api/game/day', deadline=fetch_deadline)
            except (TimeoutError, URLError, OSError):
                # Sát hạn ngày hoặc mạng chập chờn: chờ rồi hỏi lại, không dừng runner giữa trận.
                self.clock.sleep(self.poll)
                continue
            fetch_done = self.clock.monotonic()
            if raw['day'] != day:
                # Máy chủ có thể cập nhật /day chậm hơn /state một chút.
                self.clock.sleep(.1)
                continue
            mode = detect_mode(self.mode, self.game_id, remote, raw)
            if mode=='timed' and remaining is None:
                raise ValueError('Trận tính giờ thiếu thời gian còn lại; dừng trước khi nộp.')
            deadline = started+remaining if mode=='timed' else None
            if deadline is not None and deadline-self.clock.monotonic() <= self.reserve+.05:
                if notice != getattr(self, '_deadline_notice', None):
                    print('Ngày hiện tại đã hết hoặc gần hết hạn; đang chờ máy chủ chuyển ngày. '
                          'Nếu đây là Practice tự luyện, dừng và chạy lại với --mode practice.', flush=True)
                    self._deadline_notice = notice
                self.clock.sleep(self.poll)
                continue
            key = str(day)
            entry = self.journal['submitted'].get(key)
            if entry and entry['status']=='accepted':
                self.clock.sleep(self.poll)
                continue
            if not self.dry_run and mode=='timed' and own.get('submit_count', 0)>0:
                # Có thể là bài của lần chạy trước đã được nhận nhưng mất phản hồi.
                if entry and own['submit_count'] > entry.get('before_submit_count',0):
                    entry['status'] = 'accepted'
                    entry['acknowledgement'] = 'server_submit_count'
                    self.save()
                self.clock.sleep(self.poll)
                continue
            state = authoritative_state(board, raw, own, self.journal)
            snapshot = {'day': day, 'agents': raw['agents'], 'traffics': raw['traffics'], 'brands': sorted(state.brands)}
            fingerprint = hashlib.sha256(json.dumps(snapshot, sort_keys=True).encode()).hexdigest()
            write_json(self.folder/f'day_{day+1:02d}_state.json', snapshot)
            if entry and entry.get('fast') and entry['fingerprint'] != fingerprint:
                # Bài nộp nhanh chưa rõ kết quả, dấu lập từ trạng thái mô phỏng: lập lại bài từ trạng thái máy chủ.
                del self.journal['submitted'][key]
                entry = None
            if entry:
                if entry['fingerprint'] != fingerprint:
                    raise ValueError('Trạng thái đã đổi sau lần nộp chưa rõ kết quả; không gửi lại kế hoạch cũ.')
                actions = entry['actions']
            else:
                budget = self.day_budget(day, deadline)
                staged = mode=='timed' and self.resubmit and not self.dry_run and budget > 8
                actions = None
                if self.algorithm=='cpp':
                    actions, metrics, budget = self.start_cpp(board, state, day, budget, staged, mode, deadline)
                if actions is None:
                    # Không có bài C++: lập bằng planner Python; trận tính giờ thì nộp nhanh rồi tối ưu thêm.
                    if staged:
                        # Nộp sớm một bài an toàn, phần thời gian còn lại dùng để tìm bài tốt hơn.
                        budget = min(budget, max(3., .15*budget))
                    actions, metrics = self.safe_predict(board, state, budget, deadline)
                if staged and reaches_bound(board, state, actions):
                    # Đã đạt cận trên của ngày: không thể tốt hơn, nộp một lần để thời gian phản hồi thấp.
                    staged, self.session = False, None
                checked = simulate_day(board, state, actions, board.day_steps[day])
                if not checked.valid:
                    raise ValueError(f'Output không hợp lệ; chưa nộp: {checked.errors}')
                entry = {'status': 'pending', 'actions': actions, 'fingerprint': fingerprint,
                         'algorithm': self.algorithm, 'metrics': metrics, 'attempts': 0,
                         'before_submit_count': own.get('submit_count',0),
                         'stage': 'quick' if staged else 'final'}
                self.journal['submitted'][key] = entry
                write_json(self.folder/f'day_{day+1:02d}_output.txt', actions)
                source = (metrics or {}).get('source')  # hai máy: bài được chọn là của máy A hay máy B
                print(f'Ngày {day+1}: tạo output bằng {self.algorithm}, ngân sách {budget:.2f}s'
                      f'{f", bài máy {source}" if source else ""}'
                      f' (lấy /day {fetch_done-fetch_started:.1f}s, lập bài {self.clock.monotonic()-fetch_done:.1f}s).',
                      flush=True)
                if self.dry_run:
                    # Bản chạy thử không được đánh dấu như một lần nộp thật khi chạy lại.
                    del self.journal['submitted'][key]
                    self.save()
                    print('Dry run: đã kiểm tra output, không gửi lên máy chủ.',flush=True)
                    return
            if entry['attempts'] >= 3:
                raise RuntimeError('Ba lần gửi chưa xác nhận được. Checkpoint vẫn giữ nguyên kế hoạch; cần kiểm tra kết nối.')
            if deadline is not None and deadline-self.clock.monotonic()<=.05:
                entry['status'] = 'expired'
                self.save()
                print(f'Ngày {day+1}: đã quá hạn; không gửi output của ngày cũ.',flush=True)
                self.clock.sleep(self.poll)
                continue
            entry['attempts'] += 1
            self.save()
            try:
                response = self.request('POST', ENDPOINTS[mode],
                                        {'game_id':self.game_id,'day':day,'actions':actions},deadline)
            except APIError as error:
                if error.status==409:
                    current = self.request('GET','/api/game/state')
                    if current.get('day')!=day or current.get('status')=='finished':
                        entry['status'] = 'expired'
                        self.save()
                        continue
                if error.status not in (429,500,502,503,504):
                    raise
                print('Máy chủ tạm thời chưa xác nhận bài; sẽ kiểm tra lại trước khi gửi cùng output.',flush=True)
                self.clock.sleep(self.poll)
                continue
            except (URLError,TimeoutError,OSError):
                print('Mất phản hồi nộp bài; giữ nguyên output và kiểm tra ngày/trạng thái máy chủ.',flush=True)
                self.clock.sleep(self.poll)
                continue
            entry['status'], entry['response'] = 'accepted', response
            checked = simulate_day(board,state,actions,board.day_steps[day])
            self.journal.update(brands=sorted(checked.state.brands), daily_sum=checked.state.daily_sum,
                                road_history=checked.state.road_history)
            if mode=='practice':
                self.journal['last_seen_day'] = day+1
            self.save()
            completed += 1
            opened = ''
            if deadline is not None:
                limits = self.config.get('daySeconds') or []
                if day < len(limits) and limits[day]:
                    # thời gian phản hồi máy chủ tính từ lúc ngày mở tới bài cuối được nhận
                    opened = f', {limits[day]-(deadline-self.clock.monotonic()):.1f}s sau khi ngày mở'
            print(f'Ngày {day+1}: máy chủ đã nhận kế hoạch ({mode}{opened}).',flush=True)
            if entry.get('stage')=='quick':
                self.improve(board, state, day, entry, deadline, mode)
            if mode == 'timed':
                self.start_next(board, state, day, entry, deadline)
            if self.max_days is not None and completed >= self.max_days:
                return
            self.clock.sleep(self.poll)


    def start_early(self, board, kinds, opening, remote, practice=False):
        """Trận tính giờ: trạng thái đầu ngày 1 đã biết ngay khi chọn xe xong (State.initial), nên chạy luôn solver
        ngày 1 trong phần còn lại của cửa sổ chọn xe thay vì ngồi chờ (cửa sổ 30 s: chọn xe và prep xong ở khoảng giây
        21, nên ngày 1 được thêm khoảng 9 s). Ngân sách tính tới hạn ngày 1 như bình thường (mở + daySeconds[0] - margin);
        đề dễ vẫn giới hạn easy_seconds (khi đó bài có sẵn lúc ngày 1 mở nên nộp ngay). Máy B thấy state_01.txt sớm
        nên cũng bắt đầu sớm. start_cpp ngày 1 dùng lại phiên này nếu trạng thái máy chủ khớp, không thì dừng nó."""
        if self.algorithm != 'cpp' or self.dry_run or opening - self.clock.monotonic() < EARLY_MIN:
            return
        if practice:
            # Practice (--practice-selection): ngày 1 có ngân sách như mọi ngày Practice (day_budget + reserve - margin,
            # như start_cpp) cộng phần còn lại của cửa sổ chọn xe giả lập; không giới hạn đề dễ (Practice không tính
            # thời gian phản hồi).
            cpp_budget = max(1.0, opening - self.clock.monotonic() + self.day_budget(0, None) + self.reserve
                             - self.cpp.get('margin', CPP_MARGIN))
        else:
            try:
                mode = detect_mode(self.mode, self.game_id, remote)
            except ValueError:
                return
            if mode != 'timed':
                return
            limits = self.config.get('daySeconds') or []
            base = limits[0] if limits and limits[0] else 30.
            cpp_budget = max(1.0, opening + base - self.clock.monotonic() - self.cpp.get('margin', CPP_MARGIN))
            if self.pipelining() and opening - self.clock.monotonic() - PIPE_LEAD >= PIPE_MIN:
                # Giải trước: bài ngày 1 xong lúc ngày 1 mở để nộp ngay, thời gian của ngày 1 dành giải ngày 2.
                print('Giải trước ngày sau: bật (đề dễ, trận tính giờ).', flush=True)
                cpp_budget = opening - self.clock.monotonic() - PIPE_LEAD
                self.pipe_timed = True
                try:  # máy B đọc file này: bài ngày 1 phải xong trước lúc ngày 1 mở, không phải trước hạn ngày 1
                    ((self.peer_folder() or self.folder/'cpp')/PIPE_MARK).write_text('1\n', encoding='utf-8')
                except OSError:
                    pass
        if (not practice and not self.pipelining() and self.cpp.get('easy_seconds')
                and getattr(self, 'cpp_mode', None) == 'easy'):
            # Đề dễ: tính tới lúc ngày 1 mở (bài có sẵn nên nộp ngay, thời gian phản hồi gần 0), ít nhất easy_seconds.
            cap = self.cpp['easy_seconds']
            cpp_budget = min(cpp_budget, max(cap, opening - self.clock.monotonic() - .3))
        threads = self.cpp.get('threads', 8)
        worker = getattr(self, 'pair_worker', None)
        if worker is not None and worker.is_alive():
            threads = max(1, threads-self.pair_threads)
        state = State.initial(board, kinds)
        try:
            session = CppSession(self.config, board, state, cpp_budget, self.folder/'cpp',
                                 binary=self.cpp.get('bin'), threads=threads, flags=self.cpp.get('flags', ()),
                                 keep_traffic=not practice, peer_dir=self.peer_folder(), peer_wait=True)
        except Exception as error:
            print(f'Không chạy sớm được solver ngày 1 ({type(error).__name__}: {error}).', flush=True)
            return
        self.early = (session, start_key(state), 0)
        print(f'Ngày 1: chạy solver sớm trong cửa sổ chọn xe, còn {opening-self.clock.monotonic():.1f} s tới lúc '
              f'ngày 1 mở; ngân sách {cpp_budget:.1f} s.', flush=True)

    def pipelining(self):
        """Giải trước ngày sau (trận tính giờ, đề dễ): bài ngày d+1 lập trong suốt ngày d từ trạng thái dự đoán,
        nộp ngay lúc ngày d+1 mở nếu trạng thái máy chủ khớp. Q như cũ (mỗi ngày vẫn có cả ngày để giải), thời gian
        phản hồi gần 0. Đề khó (đường tắc, khung cặp ngày ngắn) chạy như cũ."""
        return (self.algorithm == 'cpp' and bool(self.cpp.get('pipeline')) and not self.dry_run
                and plays_easy(self.config, getattr(self, 'cpp_mode', None), self.cpp.get('flags')))

    def start_next(self, board, state, day, entry, deadline):
        """Bài ngày `day` đã chốt: chạy solver cho ngày sau từ trạng thái dự đoán, xong trước lúc ngày sau mở."""
        if (not self.pipelining() or deadline is None or day + 1 >= len(board.day_steps)
                or getattr(self, 'early', None) is not None):
            return
        budget = deadline - self.clock.monotonic() - PIPE_LEAD
        if budget < PIPE_MIN:
            return
        try:
            nxt = predict_next(board, self.config, state, entry['actions'], day)
        except Exception as error:
            print(f'Ngày {day+2}: không dự đoán được trạng thái ({type(error).__name__}: {error}); chạy như cũ.',
                  flush=True)
            return
        threads = self.cpp.get('threads', 8)
        worker = getattr(self, 'pair_worker', None)
        if worker is not None and worker.is_alive():
            threads = max(1, threads-self.pair_threads)
        try:
            session = CppSession(self.config, board, nxt, budget, self.folder/'cpp', binary=self.cpp.get('bin'),
                                 threads=threads, flags=self.cpp.get('flags', ()), keep_traffic=True,
                                 peer_dir=self.peer_folder(), peer_wait=True)
        except Exception as error:
            print(f'Ngày {day+2}: không chạy được solver giải trước ({type(error).__name__}: {error}).', flush=True)
            return
        self.early = (session, start_key(nxt), day + 1)
        self.pipe_timed = True
        print(f'Ngày {day+2}: giải trước từ trạng thái dự đoán, ngân sách {budget:.1f} s.', flush=True)

    def fast_next(self, board, day, deadline):
        """Giải trước, ngày `day` đã nộp xong và bài ngày sau đã có: sát giờ chuyển ngày hỏi thẳng /day (không qua
        /state), khớp trạng thái dự đoán thì nộp ngay. Trả True nếu đã nộp; False thì vòng chính xử lý như thường
        (lệch trạng thái, lỗi mạng, chưa tới giờ)."""
        early = getattr(self, 'early', None)
        if (early is None or early[2] != day + 1 or not getattr(self, 'pipe_timed', False)
                or day + 1 >= len(board.day_steps)):
            return False
        session, text, _ = early
        try:
            session.process.wait(timeout=max(0., deadline - self.clock.monotonic()))
        except Exception:
            return False
        self.clock.sleep(max(0., deadline - self.clock.monotonic() - .05))
        limits = self.config.get('daySeconds') or []
        next_deadline = deadline + (limits[day+1] if day + 1 < len(limits) and limits[day+1] else 30.)
        raw = None
        while self.clock.monotonic() < deadline + 4.:
            try:
                got = self.request('GET', '/api/game/day', deadline=deadline + 4.)
            except Exception:
                self.clock.sleep(.05)
                continue
            if got.get('day') == day + 1:
                raw = got
                break
            if isinstance(got.get('day'), int) and got['day'] > day + 1:
                return False
            self.clock.sleep(.05)
        if raw is None:
            return False
        fetched = self.clock.monotonic()
        stale = ''
        try:
            state = authoritative_state(board, raw, {}, self.journal)
            actions, source, _ = session.best()
            steps = board.day_steps[day+1]
            checked = simulate_day(board, state, actions, steps) if actions is not None else None
            if checked is not None and not checked.valid:
                # đường thật khác dự đoán nên xe đi nhanh/chậm hơn, tổng số bước lệch: nắn lại theo đường thật
                fixed = retime(board, state, actions, steps)
                checked = simulate_day(board, state, fixed, steps)
                if not checked.valid:
                    print(f'Ngày {day+2}: bài giải trước không hợp lệ trên trạng thái máy chủ kể cả khi nắn lại '
                          f'({checked.errors[:1]}); chạy lại solver.', flush=True)
                    return False
                original, actions = actions, fixed
            else:
                original = actions
            if checked is None:
                return False
            actual = start_key(state)
            if actual != text and not same_effect(board, session.state, state, original):
                # Trận nhiều đội: xe đội khác làm đổi lượt đi và tắc đường nên trạng thái thật lệch dự đoán. Giải lại
                # thì phải nộp sát hạn và cả ngày không giải trước được ngày sau; nên vẫn nộp bài giải trước nếu
                # trên trạng thái thật nó không mất loại và số suất hôm nay không kém dự đoán quá STALE_Q.
                pred = simulate_day(board, session.state, original, steps)
                gain = lambda before, r: (len(r.state.brands), r.state.daily_sum - before.daily_sum,
                                          r.state.portions - before.portions)
                (u1, d1, q1), (u0, d0, q0) = gain(state, checked), gain(session.state, pred)
                if not pred.valid or u1 < u0 or d1 < d0 or q1 < q0 - STALE_Q:
                    print(f'Ngày {day+2}: trạng thái lệch dự đoán ({key_diff(text, actual)}); bài giải trước trên '
                          f'trạng thái thật {d1} loại {q1} suất so với dự đoán {d0} loại {q0} suất; chạy lại solver.',
                          flush=True)
                    return False
                stale = f' (trạng thái lệch dự đoán: {key_diff(text, actual)}; bài vẫn {d1} loại {q1} suất, dự đoán {d0}/{q0})'
        except Exception as error:
            print(f'Ngày {day+2}: nộp nhanh lỗi ({type(error).__name__}: {error}); xử lý như thường.', flush=True)
            return False
        self.early = None
        key = str(day + 1)
        snapshot = {'day': day + 1, 'agents': raw['agents'], 'traffics': raw['traffics'], 'brands': sorted(state.brands)}
        write_json(self.folder/f'day_{day+2:02d}_state.json', snapshot)
        entry = {'status': 'pending', 'actions': actions,
                 'fingerprint': hashlib.sha256(json.dumps(snapshot, sort_keys=True).encode()).hexdigest(),
                 'algorithm': 'cpp', 'metrics': {'algorithm': 'cpp', 'source': source, 'early': True},
                 'attempts': 1, 'before_submit_count': 0, 'stage': 'final', 'fast': True}
        self.journal['submitted'][key] = entry
        write_json(self.folder/f'day_{day+2:02d}_output.txt', actions)
        self.save()
        try:
            response = self.request('POST', ENDPOINTS['timed'],
                                    {'game_id': self.game_id, 'day': day + 1, 'actions': actions}, next_deadline)
        except Exception as error:
            # Vòng chính thấy bài đang chờ: so số lần nộp trên máy chủ, gửi lại nếu cần (tối đa 3 lần).
            print(f'Ngày {day+2}: nộp nhanh chưa xác nhận ({type(error).__name__}); kiểm tra lại.', flush=True)
            return True
        entry['status'], entry['response'] = 'accepted', response
        self.journal.update(brands=sorted(checked.state.brands), daily_sum=checked.state.daily_sum,
                            road_history=checked.state.road_history)
        self.save()
        opened = (limits[day+1] if day + 1 < len(limits) and limits[day+1] else 30.) - (next_deadline - self.clock.monotonic())
        print(f'Ngày {day+2}: máy chủ đã nhận bài giải trước (timed, {opened:.1f}s sau khi ngày mở, lấy /day '
              f'{fetched - deadline:.1f}s sau hạn ngày trước), bài máy {source}{stale}.', flush=True)
        self.start_next(board, state, day + 1, entry, next_deadline)
        return True

    def take_early(self, state, day, peer_wait):
        """Phiên solver đã chạy trước cho ngày này (ngày 1: từ cửa sổ chọn xe; giải trước: từ ngày hôm trước), nếu
        trạng thái máy chủ khớp trạng thái đã dùng; không khớp thì dừng nó."""
        early, self.early = getattr(self, 'early', None), None
        if early is None:
            return None
        session, text, early_day = early
        actual = start_key(state)
        if day == early_day and text == actual:
            session.peer_dir, session.peer_wait = self.peer_folder(), peer_wait
            print(f'Ngày {day+1}: dùng solver đã chạy trước từ {time.time()-session.started:.1f} s trước.', flush=True)
            return session
        why = key_diff(text, actual) if day == early_day else f'phiên chạy trước là của ngày {early_day+1}'
        if day == early_day and session.process.poll() is not None:
            try:
                actions = session.best()[0]
            except Exception:
                actions = None
            if same_effect(session.board, session.state, state, actions):
                print(f'Ngày {day+1}: trạng thái khác dự đoán ({why}) nhưng bài giải trước chạy ra đúng kết quả; '
                      'dùng bài đó.', flush=True)
                return session
        print(f'Ngày {day+1}: trạng thái khác lúc chạy trước ({why}); bỏ phiên đó, chạy lại solver.', flush=True)
        try:
            session.process.kill()
            session.process.wait(timeout=5)
        except Exception:
            pass
        session.log.close()
        return None

    def start_cpp(self, board, state, day, budget, staged, mode, deadline=None):
        """Khởi động solver C++ cho ngày này.

        staged (trận tính giờ, có nộp lại): lập nhanh một bài bằng tour Python để nộp ngay, C++ chạy
        song song tới gần hết ngân sách, improve() nộp lại bài C++ qua session.choose().
        Không staged (Practice / chạy thử): chờ C++ rồi dùng luôn; C++ lỗi thì về tour Python.
        Trả (actions, metrics, budget đã dùng cho bài đầu) hoặc (None, None, budget) để dùng tour Python.
        """
        # budget đã trừ --reserve (dành cho bài nhanh và mạng). Bài nhanh đã nộp làm dự phòng nên C++ được chạy
        # tới còn CPP_MARGIN giây trước hạn (đủ chờ tiến trình, simulate và POST).
        cpp_budget = max(1.0, budget + self.reserve - self.cpp.get('margin', CPP_MARGIN))
        if staged and mode == 'timed' and self.pipelining():
            # Giải trước lệch (trận nhiều đội) nên phải giải lại: chỉ dùng nửa ngân sách để phần còn lại giải trước
            # ngày sau, không thì từ đó tới hết trận ngày nào cũng nộp sát hạn. Q gần như không đổi từ 8 s tới 28 s.
            cpp_budget = min(cpp_budget, max(PIPE_MIN, 0.5 * cpp_budget))
        if getattr(self, 'cpp_mode', None) is None:
            # Chạy lại giữa trận (không qua cửa sổ chọn xe): lấy chế độ solver đã lưu, không thì đề dễ bị chạy đủ giờ.
            self.cpp_mode = saved_mode(self.folder/'cpp')
        if self.cpp.get('easy_seconds') and getattr(self, 'cpp_mode', None) == 'easy' and mode != 'practice':
            # Đề dễ (--auto 2 chọn easy: D không bị đe doạ): nộp sớm, thời gian phản hồi là tiêu chí phụ.
            # Practice không tính thời gian phản hồi (bảng xếp hạng ghi 0 s mọi đội) nên chạy đủ ngân sách.
            cpp_budget = min(cpp_budget, self.cpp['easy_seconds'])
        peer_wait = self.peer_check(day, deadline)
        threads = self.cpp.get('threads', 8)
        worker = getattr(self, 'pair_worker', None)
        if worker is not None and worker.is_alive():
            threads = max(1, threads-self.pair_threads)  # chế độ một máy: nhường luồng cho khung cặp ngày
        session = self.take_early(state, day, peer_wait)
        if staged and session is not None and session.process.poll() is None \
                and session.started + session.budget - time.time() < 1.5:
            # Phiên chạy trước sắp xong (chậm hơn dự kiến một chút lúc ngày mở): chờ nó thay vì lập bài nhanh.
            try:
                session.process.wait(timeout=max(0., session.until - time.time()))
            except Exception:
                pass
        try:
            if session is None:
                session = CppSession(self.config, board, state, cpp_budget, self.folder/'cpp',
                                     binary=self.cpp.get('bin'), threads=threads,
                                     flags=self.cpp.get('flags', ()), keep_traffic=(mode=='timed'),
                                     peer_dir=self.peer_folder(), peer_wait=peer_wait)
        except Exception as error:
            print(f'Không chạy được solver C++ ({type(error).__name__}: {error}); dùng tour Python.', flush=True)
            return None, None, budget
        if staged and session.process.poll() is not None:
            # Phiên chạy sớm (đề dễ) đã xong trước khi ngày mở: nộp luôn bài C++, không cần bài nhanh.
            self.session = session
            try:
                actions, source, _ = session.best()
            except Exception as error:
                print(f'Solver C++ lỗi ({type(error).__name__}: {error}).', flush=True)
                actions, source = None, None
            if actions is not None:
                return actions, {'algorithm': 'cpp', 'source': source, 'early': True}, 0.
            self.session = None
        if staged:
            self.session = session
            quick = min(budget, max(3., .12*budget))
            try:
                plan = plan_day(board, state, board.day_steps[day], 'tour', quick)
                return plan.actions, {'algorithm': 'tour', 'cpp_pending': True}, quick
            except Exception as error:
                print(f'Planner nhanh lỗi ({error}); dùng Greedy.', flush=True)
                plan = plan_day(board, state, board.day_steps[day], 'greedy', min(quick, 2.))
                return plan.actions, {'algorithm': 'greedy', 'cpp_pending': True}, quick
        try:
            actions, source, _ = session.best()
        except Exception as error:
            print(f'Solver C++ lỗi ({type(error).__name__}: {error}).', flush=True)
            actions, source = None, None
        if actions is not None:
            return actions, {'algorithm': 'cpp', 'source': source}, budget
        print(f'Ngày {day+1}: solver C++ không trả kế hoạch hợp lệ (mã {session.process.returncode}); '
              'dùng tour Python.', flush=True)
        return None, None, max(1., budget-cpp_budget)

    def improve(self, board, state, day, entry, deadline, mode):
        """Máy chủ giữ bài hợp lệ cuối cùng: chỉ nộp lại khi simulator xác nhận bài mới tốt hơn."""
        entry['stage'] = 'final'
        budget = self.day_budget(day, deadline)
        if budget < 2:
            self.save()
            return
        if isinstance(self.session, CppSession):
            self.improve_cpp(board, state, day, entry, deadline, mode)
            return
        try:
            better, metrics = self.predictor(board, state, self.algorithm, budget)
            old_key = plan_key(board, state, entry['actions'], objective=self.parallel_objective)
            new_key = plan_key(board, state, better, objective=self.parallel_objective)
        except Exception as error:
            entry['improve'] = {'error': f'{type(error).__name__}: {error}'[:200]}
            self.save()
            print(f'Ngày {day+1}: tối ưu thêm lỗi ({error}); giữ bài đã nộp.', flush=True)
            return
        entry['improve'] = {'old_key': old_key, 'new_key': new_key, 'budget': round(budget, 2)}
        if new_key is None or old_key is not None and new_key <= old_key:
            self.save()
            print(f'Ngày {day+1}: bài tối ưu thêm không tốt hơn; giữ bài đã nộp.', flush=True)
            return
        if deadline is not None and deadline-self.clock.monotonic() <= .5:
            self.save()
            print(f'Ngày {day+1}: hết giờ trước khi nộp lại; giữ bài đã nộp.', flush=True)
            return
        try:
            response = self.request('POST', ENDPOINTS[mode],
                                    {'game_id': self.game_id, 'day': day, 'actions': better}, deadline)
        except (APIError, URLError, TimeoutError, OSError) as error:
            entry['improve']['error'] = str(error)[:200]
            self.save()
            print(f'Ngày {day+1}: nộp lại lỗi ({error}); máy chủ vẫn giữ bài đầu.', flush=True)
            return
        checked = simulate_day(board, state, better, board.day_steps[day])
        entry.update(actions=better, metrics=metrics, response=response)
        entry['improve']['accepted'] = True
        self.journal.update(brands=sorted(checked.state.brands), daily_sum=checked.state.daily_sum,
                            road_history=checked.state.road_history)
        write_json(self.folder/f'day_{day+1:02d}_output.txt', better)
        self.save()
        print(f'Ngày {day+1}: đã nộp lại bài tốt hơn {old_key} thành {new_key}.', flush=True)

    def improve_cpp(self, board, state, day, entry, deadline, mode):
        """Nộp lại bài C++ (máy A hoặc máy B) nếu không kém bài nhanh đã nộp (một lần, nếu còn giờ)."""
        session, self.session = self.session, None
        try:
            better, info = session.choose(entry['actions'])
        except Exception as error:
            entry['improve'] = {'error': f'{type(error).__name__}: {error}'[:200]}
            self.save()
            print(f'Ngày {day+1}: solver C++ lỗi ({error}); giữ bài đã nộp.', flush=True)
            return
        entry['improve'] = {key: (list(value) if isinstance(value, tuple) else value) for key, value in info.items()}
        if better is None:
            self.save()
            print(f'Ngày {day+1}: bài C++ không hơn bài đã nộp '
                  f'({info["submitted_value"]} so với {info["best_value"]}); giữ bài đã nộp.', flush=True)
            return
        if deadline is not None and deadline-self.clock.monotonic() <= .5:
            self.save()
            print(f'Ngày {day+1}: hết giờ trước khi nộp lại; giữ bài đã nộp.', flush=True)
            return
        try:
            response = self.request('POST', ENDPOINTS[mode],
                                    {'game_id': self.game_id, 'day': day, 'actions': better}, deadline)
        except (APIError, URLError, TimeoutError, OSError) as error:
            entry['improve']['error'] = str(error)[:200]
            self.save()
            print(f'Ngày {day+1}: nộp lại lỗi ({error}); máy chủ vẫn giữ bài đầu.', flush=True)
            return
        checked = simulate_day(board, state, better, board.day_steps[day])
        entry.update(actions=better, response=response)
        entry['improve']['accepted'] = True
        self.journal.update(brands=sorted(checked.state.brands), daily_sum=checked.state.daily_sum,
                            road_history=checked.state.road_history)
        write_json(self.folder/f'day_{day+1:02d}_output.txt', better)
        self.save()
        source = f', bài máy {info["source"]}' if info.get('source') else ''
        print(f'Ngày {day+1}: nộp lại bài C++ {info["submitted_value"]} thành {info["best_value"]}{source}.',
              flush=True)


def preflight(api, game_id, folder, workers, reserve, cpp=None):
    """Kiểm tra trước trận, chỉ gửi GET: token, kết nối, config, máy, planner. Trả về số cảnh báo."""
    warnings = 0

    def report(ok, message):
        nonlocal warnings
        warnings += not ok
        print(('OK        ' if ok else 'CẢNH BÁO  ') + message, flush=True)

    expires = getattr(api, 'expires_at', None)
    if expires is None:
        report(False, 'Không đọc được hạn token; vẫn có thể dùng nếu máy chủ chấp nhận.')
    else:
        hours = (expires-time.time())/3600
        report(hours > 3, f'Token đội {api.team_id} còn hạn {hours:.1f} giờ.')
    latencies, config = [], None
    for _ in range(3):
        started = time.perf_counter()
        try:
            remote = api.request('GET', '/api/game/state', game_id=game_id, timeout=10)
            latencies.append(time.perf_counter()-started)
        except (APIError, URLError, TimeoutError, OSError) as error:
            report(False, f'Không đọc được trạng thái trận: {error}')
            return warnings + 1
    worst = max(latencies)
    report(worst < 1.0, f'Độ trễ /state: {", ".join(f"{x:.2f}" for x in latencies)} giây.')
    own = remote.get('teams', {}).get(str(api.team_id))
    report(own is not None, f'Trạng thái trận: {remote.get("status")}, ngày API {remote.get("day")}, '
                            f'đội mình {"có" if own is not None else "KHÔNG có"} trong trận.')
    try:
        config = api.request('GET', '/api/game/config', game_id=game_id, timeout=10)
    except APIError as error:
        report(False, f'Chưa đọc được config ({error}); có thể BTC chưa mở trận.')
    if config is not None:
        board = Board.from_dict(config)
        seconds = config.get('daySeconds') or []
        report(bool(seconds), f'Bản đồ {board.width}x{board.height}, {len(board.starts)} xe, {len(board.spots)} điểm, '
                              f'{len(board.day_steps)} ngày; daySeconds {sorted(set(seconds))}, '
                              f'chọn vai trò {config.get("agent_selection_time_limit")} giây, '
                              f'{config.get("players", "?")} đội.')
        if seconds:
            report(min(seconds)-reserve >= 5, f'Ngân sách lập kế hoạch nhỏ nhất {min(seconds)-reserve:.0f} giây/ngày.')
    cores = os.cpu_count() or 1
    report(cores >= workers+2, f'{cores} nhân CPU, dùng {workers} tiến trình song song.')
    if workers > 1:
        from .tour import warm_up
        started = time.perf_counter()
        ok = warm_up(workers)
        report(ok and time.perf_counter()-started < 10,
               f'Khởi động {workers} tiến trình mất {time.perf_counter()-started:.1f} giây.')
    try:
        Path(folder).mkdir(parents=True, exist_ok=True)
        write_json(Path(folder)/'preflight.json', {'checked_at': time.time()})
        report(True, f'Ghi được thư mục checkpoint {folder}.')
    except OSError as error:
        report(False, f'Không ghi được thư mục checkpoint: {error}')
    if config is not None:
        board = Board.from_dict(config)
        state = State.initial(board, [0]*(len(board.starts)-1)+[1])
        started = time.perf_counter()
        plan = plan_day(board, state, board.day_steps[0], 'tour', 3., workers=workers)
        valid = simulate_day(board, state, plan.actions, board.day_steps[0]).valid
        report(valid and not plan.fallback and time.perf_counter()-started < 4.5,
               f'Thử lập kế hoạch ngày 1 (3 giây): {time.perf_counter()-started:.1f} giây, '
               f'hợp lệ={valid}, dự phòng={plan.fallback}.')
    if config is not None and cpp is not None:
        # Solver C++: binary đúng kích thước đề chạy được, lập ngày 1 trong ngân sách và kế hoạch hợp lệ.
        binary = binary_for(config, cpp.get('bin'))
        report(binary.exists(), f'Solver C++: {binary}')
        if binary.exists():
            board = Board.from_dict(config)
            state = State.initial(board, [0]*(len(board.starts)-1)+[1])
            started = time.perf_counter()
            try:
                session = CppSession(config, board, state, 3., Path(folder)/'cpp_preflight', binary=cpp.get('bin'),
                                     threads=cpp.get('threads', 8), flags=cpp.get('flags', ()))
                actions = session.result()
                code = session.process.returncode
            except Exception as error:
                actions, code = None, f'{type(error).__name__}: {error}'
            elapsed = time.perf_counter()-started
            report(actions is not None and elapsed < 4.5,
                   f'Thử solver C++ ngày 1 (3 giây, {cpp.get("threads", 8)} luồng): {elapsed:.1f} giây, '
                   f'mã thoát {code}, kế hoạch {"hợp lệ" if actions is not None else "KHÔNG có"}.')
    print('Nhắc: cắm sạc, tắt chế độ ngủ/cập nhật Windows, không chạy việc khác trên máy trong trận.')
    print(f'Kết quả: {warnings} cảnh báo.' if warnings else 'Kết quả: sẵn sàng.')
    return warnings


def main():
    parser = argparse.ArgumentParser(description='Tự lấy trạng thái và nộp kế hoạch HEXUDON trên website BTC Việt Nam.')
    parser.add_argument('game_id',nargs='?',help='ID trận, ID Practice hoặc tên câu như Q02; có thể nhập khi được hỏi')
    parser.add_argument('--game-id',dest='id_option')
    parser.add_argument('--match',type=int,help='Mã trận chứa câu khi tên câu có ở nhiều trận (xem phan_tich_map.py --danh-sach)')
    parser.add_argument('--algorithm','--predict',choices=['greedy','lookahead','tour','cpp'],default='greedy')
    parser.add_argument('--cpp-bin',help='Đường dẫn solver C++ (mặc định cpp/hexudon.exe)')
    parser.add_argument('--cpp-threads',type=int,default=max(1,(os.cpu_count() or 2)-1),
                        help='Số luồng cho solver C++')
    parser.add_argument('--single-machine',action='store_true',
                        help='Chỉ một máy: tự tính khung cặp ngày ngắn trong nền bằng nửa số luồng C++')
    parser.add_argument('--peer-dir',nargs='?',const='cpp',
                        help='Portfolio hai máy: thư mục máy B ghi bài day_XX_seedB.txt; chỉ ghi --peer-dir (không '
                             'giá trị) = thư mục cpp của trận. Máy A chọn bài tốt hơn giữa hai máy rồi nộp; B không nộp')
    parser.add_argument('--cpp-margin',type=float,default=CPP_MARGIN,
                        help='Giây trước hạn ngày mà solver C++ phải xong để kịp kiểm tra và nộp (mặc định 2: máy chủ qua LAN)')
    parser.add_argument('--cpp-easy-seconds',type=float,default=0.,
                        help='Giây cho solver C++ mỗi ngày khi prep xếp đề là dễ (--auto 2). Mặc định 0 = đủ ngân sách như '
                             'đề khó, vì xếp hạng theo U, D, Q rồi mới tới thời gian phản hồi')
    parser.add_argument('--cpp-no-early',action='store_true',
                        help='Không chạy sớm solver ngày 1 trong phần còn lại của cửa sổ chọn xe (mặc định có chạy)')
    parser.add_argument('--no-pipeline',action='store_true',
                        help='Tắt giải trước ngày sau (mặc định bật ở trận tính giờ, đề dễ: bài ngày sau lập trong ngày '
                             'hôm trước từ trạng thái dự đoán, nộp ngay lúc ngày mở nếu trạng thái khớp)')
    parser.add_argument('--practice-selection',type=float,default=0.,
                        help='Practice hai máy: giữ cửa sổ chọn xe S giây trước ngày 1 như khi thi (30), solver ngày 1 '
                             'chạy sớm trong đó; máy B cần --practice-lead S. 0 = tắt (Practice sang ngày 1 ngay)')
    parser.add_argument('--cpp-flags',default='',
                        help='Cờ cho solver C++ mode day; rỗng = DEFAULT_FLAGS trong cpp_bridge.py')
    parser.add_argument('--mode',choices=['auto','timed','practice'],default='auto')
    parser.add_argument('--seconds',type=float,
                        help='Trần giây lập kế hoạch mỗi ngày; mặc định daySeconds của config trừ --reserve')
    parser.add_argument('--reserve',type=float,default=4.,
                        help='Giây chừa trong mỗi thời hạn để lấy /day, kiểm tra và nộp bài')
    parser.add_argument('--no-resubmit',action='store_true',
                        help='Trận tính giờ: không nộp sớm rồi nộp lại bài tốt hơn')
    parser.add_argument('--selection-seconds',type=float,
                        help='Giây chọn vai trò; mặc định agent_selection_time_limit của config trừ --reserve')
    parser.add_argument('--roles',choices=['auto','all-patrol','last-supply'],default='auto')
    parser.add_argument('--types',nargs='+',type=int,help='Vai trò cụ thể, ưu tiên hơn --roles')
    parser.add_argument('--team',help='Mặc định lấy ID đội từ token')
    parser.add_argument('--env',default=str(ROOT/'.env'))
    parser.add_argument('--base-url',default=None,help='Mặc định HEXUDON_BASE_URL trong .env')
    parser.add_argument('--run-dir',help='Thư mục mới nếu đã reset trận trên website')
    parser.add_argument('--wait-open',action='store_true',
                        help='Mock/thử lệnh thi: chờ vòng mới mở chọn xe rồi mới vào (bật lệnh lúc nào cũng được)')
    parser.add_argument('--poll',type=float,default=1.)
    parser.add_argument('--workers',type=int,
                        help='Số tiến trình chạy seed song song cho tour; mặc định số nhân CPU trừ 2')
    parser.add_argument('--seed', type=int, default=0, help='Seed đầu tiên; mỗi tiến trình dùng một seed kế tiếp')
    parser.add_argument('--parallel-objective', choices=['score', 'lookahead'], default='lookahead',
                        help='score: chọn theo U,D,Q cuối ngày; lookahead: xét thêm dự báo loại ngày mai')
    parser.add_argument('--max-days',type=int)
    parser.add_argument('--dry-run',action='store_true')
    parser.add_argument('--inspect',action='store_true',help='Chỉ đọc cấu hình/trạng thái, không chọn vai trò hay nộp bài')
    parser.add_argument('--preflight',action='store_true',
                        help='Kiểm tra trước trận (token, kết nối, config, CPU, planner); chỉ gửi GET, không nộp bài')
    args=parser.parse_args()
    env=env_values(args.env)
    game_id=args.game_id or args.id_option or env.get('HEXUDON_GAME_ID') or input('ID trận đấu: ').strip()
    if not re.fullmatch(r'[A-Za-z0-9_-]+(?::[0-9]+)?',game_id):
        parser.error('ID trận không hợp lệ; chỉ nhập ID, không nhập toàn bộ URL.')
    workers=args.workers if args.workers is not None else (
        max(1,min(14,(os.cpu_count() or 2)-2)) if args.algorithm=='tour' else 1)
    cpp={'bin':args.cpp_bin,'threads':args.cpp_threads,'margin':args.cpp_margin,'flags':args.cpp_flags.split(),'easy_seconds':args.cpp_easy_seconds,
         'early':not args.cpp_no_early,
         'pipeline':not args.no_pipeline,
         'practice_selection':args.practice_selection,
         'single':args.single_machine,'peer_dir':args.peer_dir} if args.algorithm=='cpp' else None
    if workers < 1:
        parser.error('--workers phải ít nhất là 1.')
    if (args.seconds is not None and args.seconds<=0) or args.reserve<1 or args.poll<=0 or (
            args.selection_seconds is not None and args.selection_seconds<0):
        parser.error('Ngân sách và poll phải dương; reserve ít nhất một giây.')
    if args.max_days is not None and args.max_days<1:
        parser.error('--max-days phải ít nhất là 1.')
    api=LiveAPI(args.env,args.base_url)
    if not GAME_ID.fullmatch(game_id):
        # Tên câu (Q02) được đổi thành game_id qua danh sách trận của website.
        practice={'practice':True,'timed':False}.get(args.mode)
        try:
            resolved=resolve_game_id(api,game_id,args.match,practice)
        except ValueError as error:
            parser.error(str(error))
        except (APIError,URLError,TimeoutError,OSError) as error:
            print(f'Không đọc được danh sách trận ({error}); dùng nguyên ID đã nhập.',flush=True)
            resolved=game_id
        if resolved!=game_id:
            print(f'Câu {game_id} có game_id {resolved}',flush=True)
        game_id=resolved
    team=str(args.team or env.get('HEXUDON_TEAM_ID') or api.team_id or '')
    if ':' in game_id and game_id.rsplit(':',1)[1]!=team:
        parser.error('Hậu tố ID Practice không khớp ID đội trong token/--team.')
    folder=Path(args.run_dir) if args.run_dir else ROOT/'results/live'/f"{game_id.split(':')[0]}_{team}"
    if args.preflight:
        parser.exit(1 if preflight(api,game_id,folder,workers,args.reserve,cpp) else 0)
    runner=MatchRunner(api,game_id,folder,algorithm=args.algorithm,mode=args.mode,seconds=args.seconds,
        reserve=args.reserve,selection_seconds=args.selection_seconds,roles=args.roles,kinds=args.types,
        poll=args.poll,dry_run=args.dry_run,inspect=args.inspect,max_days=args.max_days,team_id=team,
        predictor=partial(predict,workers=workers,seed=args.seed,parallel_objective=args.parallel_objective),
        resubmit=not args.no_resubmit,workers=workers,seed=args.seed,parallel_objective=args.parallel_objective,
        wait_open=args.wait_open,
        cpp=cpp)
    try:
        with run_lock(folder):
            finished = runner.run()
        # Chỉ dọn sau khi máy chủ xác nhận hết trận và đã nhả khóa tệp trên Windows.
        if finished:
            cleanup_run(folder)
            print('Đã dọn dữ liệu chạy tạm của trận.', flush=True)
    except KeyboardInterrupt:
        print('\nĐã dừng. Chạy lại cùng lệnh để tiếp tục từ trạng thái máy chủ.')
    except (ValueError,RuntimeError,URLError,TimeoutError,OSError) as error:
        parser.exit(1,f'Lỗi: {error}\nCheckpoint: {runner.checkpoint}\n')


if __name__=='__main__':
    main()
