"""Trao file giữa máy A và máy B qua một kết nối ssh, khi máy B không gắn được thư mục chia sẻ của A.

Dùng khi máy B không có quyền mount (container, không sudo, không fuse) nhưng máy A ssh vào được B:
    python -X utf8 experiments/lan/ssh_relay.py local <thư mục cpp của A> <user@host> <thư mục dest trên B>
Máy A tự mở `ssh user@host python3 -u ~/BTL_TTUD/experiments/lan/ssh_relay.py remote <dest>`; hai đầu cùng quét
thư mục mỗi 0,2 s, file nào đổi nội dung thì gửi sang đầu kia (ghi .tmp rồi đổi tên, như machine_b). File vừa nhận
được nhớ theo mã băm nên không gửi ngược lại. Bỏ qua *.tmp, *.log, cpp_* (file riêng của solver máy A).
Máy B chạy bình thường với --dest <thư mục dest trên B>. Mất kết nối thì tự nối lại sau 1 s.
"""
import base64
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import time

SKIP_SUFFIX = (".tmp", ".log", ".probe")
SKIP_PREFIX = ("cpp_",)


class Mirror:
    def __init__(self, folder):
        self.folder = Path(folder)
        self.folder.mkdir(parents=True, exist_ok=True)
        self.known = {}  # tên -> (size, mtime_ns, sha)
        self.lock = threading.Lock()

    def write(self, name, data):
        sha = hashlib.sha1(data).hexdigest()
        with self.lock:
            tmp = self.folder / (name + ".relay.tmp")
            tmp.write_bytes(data)
            for attempt in range(10):  # Windows: đích đang mở để đọc (PeerWatch) thì os.replace báo Access denied
                try:
                    os.replace(tmp, self.folder / name)
                    break
                except PermissionError:
                    if attempt == 9:
                        raise
                    time.sleep(0.02)
            st = (self.folder / name).stat()
            self.known[name] = (st.st_size, st.st_mtime_ns, sha)

    def changed(self):
        out = []
        with self.lock:
            for entry in os.scandir(self.folder):
                name = entry.name
                if not entry.is_file() or name.endswith(SKIP_SUFFIX) or name.startswith(SKIP_PREFIX):
                    continue
                try:
                    st = entry.stat()
                    old = self.known.get(name)
                    if old and old[0] == st.st_size and old[1] == st.st_mtime_ns:
                        continue
                    data = Path(entry.path).read_bytes()
                except OSError:
                    continue
                sha = hashlib.sha1(data).hexdigest()
                self.known[name] = (st.st_size, st.st_mtime_ns, sha)
                if old and old[2] == sha:
                    continue
                out.append((name, data))
        return out


def pump(mirror, reader, writer, log):
    """Đọc tin từ reader (dòng JSON) ghi vào mirror; luồng chính gửi file đổi qua writer."""
    def receive():
        for line in reader:
            try:
                msg = json.loads(line)
                mirror.write(msg["n"], base64.b64decode(msg["d"]))
            except Exception as error:  # dòng hỏng: bỏ qua
                log(f"bỏ tin hỏng: {error}")
    thread = threading.Thread(target=receive, daemon=True)
    thread.start()
    while thread.is_alive():
        for name, data in mirror.changed():
            writer.write((json.dumps({"n": name, "d": base64.b64encode(data).decode()}) + "\n").encode())
        writer.flush()
        time.sleep(0.2)


def main():
    mode = sys.argv[1]
    if mode == "remote":  # chạy trên máy B, nói chuyện qua stdin/stdout của ssh
        mirror = Mirror(os.path.expanduser(sys.argv[2]))
        pump(mirror, sys.stdin, sys.stdout.buffer, lambda text: print(text, file=sys.stderr, flush=True))
        return
    local, host, dest = sys.argv[2:5]
    mirror = Mirror(local)

    def log(text):
        print(f"[relay {time.strftime('%H:%M:%S')}] {text}", flush=True)

    while True:
        cmd = ["ssh", "-o", "BatchMode=yes", "-o", "ServerAliveInterval=5", "-o", "ServerAliveCountMax=6",
               "-o", "ConnectTimeout=15", host,
               f"python3 -u ~/BTL_TTUD/experiments/lan/ssh_relay.py remote {dest}"]
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        log(f"nối {host}:{dest} <-> {local}")
        lines = (line.decode() for line in proc.stdout)
        mirror.known.clear()  # nối lại: gửi lại mọi file để đầu kia đủ
        try:
            pump(mirror, lines, proc.stdin, log)
        except OSError as error:
            log(f"mất kết nối: {error}")
        proc.kill()
        time.sleep(1.0)


if __name__ == "__main__":
    main()
