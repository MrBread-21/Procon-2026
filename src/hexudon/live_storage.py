"""Lưu checkpoint, khóa lượt chạy và dọn dữ liệu tạm."""

from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
import shutil
import time


def clear_solver_files(folder, keep=('machine_b.alive',)):
    """Xóa file solver/máy B của lượt trước trong <folder>/cpp (trạng thái, bài, cache, khung). Mock dùng lại cùng ID cho
    mọi vòng nên thư mục mặc định còn state_10.txt của vòng cũ thì máy B tưởng trận đã tới ngày 10. Giữ nhịp tim máy B."""
    cpp = Path(folder) / 'cpp'
    if not cpp.is_dir():
        return
    for path in cpp.iterdir():
        if path.is_file() and path.name not in keep:
            try:
                path.unlink()
            except OSError:
                pass


def cleanup_run(folder):
    """Chỉ xóa các tệp do runner tạo, giữ nguyên dữ liệu khác trong thư mục."""
    folder = Path(folder)
    names = {'checkpoint.json', 'preview_checkpoint.json', 'config.json',
             'server_state.json', 'result.json', 'types.json', 'runner.lock'}
    for path in folder.iterdir():
        if path.is_file() and (path.name in names or
                re.fullmatch(r'day_\d+_(state\.json|output\.txt)', path.name)):
            path.unlink()
    # Thư mục cpp (log solver từng ngày, dùng để phân tích) đổi tên thành cpp_done thay vì xoá: lượt sau cùng ID (Mock)
    # không còn file trạng thái cũ làm máy B nhảy sai ngày. Đổi tên không được (máy B còn mở file) thì xoá file trong đó.
    cpp, done = folder / 'cpp', folder / 'cpp_done'
    if cpp.is_dir():
        shutil.rmtree(done, ignore_errors=True)
        try:
            cpp.rename(done)
        except OSError:
            clear_solver_files(folder, keep=())
    if not any(folder.iterdir()):
        folder.rmdir()


@contextmanager
def run_lock(folder):
    """Khóa được hệ điều hành tự nhả nếu chương trình bị tắt giữa chừng."""
    path = Path(folder)/'runner.lock'
    handle = path.open('a+b')
    if path.stat().st_size == 0:
        handle.write(b'0')
        handle.flush()
    handle.seek(0)
    locked = False
    try:
        if os.name == 'nt':
            import msvcrt
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        locked = True
        yield
    finally:
        if locked:
            handle.seek(0)
            if os.name == 'nt':
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
        handle.close()


def write_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + '.tmp')
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
    # Windows từ chối thay tệp khi trình quét virus/lập chỉ mục đang mở nó trong chốc lát;
    # thử lại vài lần để một lần khóa thoáng qua không làm dừng runner giữa trận.
    for attempt in range(20):
        try:
            temporary.replace(path)
            return
        except PermissionError:
            if attempt == 19:
                raise
            time.sleep(.05)
