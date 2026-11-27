import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from hexudon.cpp_bridge import easy_cap  # noqa: E402


def test_off_keeps_easy_seconds():
    cfg = {"daySteps": [81, 147, 72, 198, 91, 62, 184, 119, 193, 85]}
    assert [easy_cap(cfg, d, 6.0) for d in range(10)] == [6.0] * 10


def test_day_before_short_day_gets_more_time():
    # Mock Q06: TB 123,2 bước, ngắn (< 0,6 × TB = 73,9) là ngày 3 (72) và ngày 6 (62) -> ngày 2 và 5 (index 1, 4)
    cfg = {"daySteps": [81, 147, 72, 198, 91, 62, 184, 119, 193, 85]}
    caps = [easy_cap(cfg, d, 6.0, 12.0) for d in range(10)]
    assert caps == [6.0, 12.0, 6.0, 6.0, 12.0, 6.0, 6.0, 6.0, 6.0, 6.0]


def test_never_lowers_and_last_day_unchanged():
    cfg = {"daySteps": [100, 10, 100]}
    assert easy_cap(cfg, 0, 6.0, 4.0) == 6.0  # short_seconds nhỏ hơn: giữ easy_seconds
    assert easy_cap(cfg, 2, 6.0, 12.0) == 6.0  # ngày cuối: không có ngày sau
    assert easy_cap({}, 0, 6.0, 12.0) == 6.0
