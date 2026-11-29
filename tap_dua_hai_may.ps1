param(
    [int]$CPP_THREADS = 7,
    [string]$PRACTICE_MATCH = "11",
    [string]$MOCK_MATCH = "14"
)

# Lấy danh sách câu từ phan_tich_map.py
function Get-Questions {
    param([string]$Match, [string]$Type)
    $output = & python -X utf8 phan_tich_map.py --danh-sach
    $questions = @()
    $in_match = $false

    foreach ($line in $output -split "`n") {
        if ($line -match "== Trận $Match") {
            $in_match = $true
            if ($Type -eq "mock" -and $line -match "Mock") {
                continue
            }
            if ($Type -eq "practice" -and $line -match "Practice") {
                continue
            }
        }
        elseif ($in_match -and $line -match "== Trận") {
            break
        }
        elseif ($in_match -and $line -match "^\s+(Q\d+)\s+") {
            $questions += $matches[1]
        }
    }
    return $questions
}

# Reset câu Practice
function Reset-PracticeQuestion {
    param([string]$Question)
    Write-Host "Reset $Question..." -ForegroundColor Yellow
    $code = @"
import sys; sys.path.insert(0, 'src')
from hexudon.live_api import LiveAPI, resolve_game_id
api = LiveAPI('.env')
game_id = resolve_game_id(api, '$Question', practice=True)
result = api.request('POST', '/api/game/practice/reset', body={'game_id': game_id})
print(f'Reset {game_id}: {result}')
"@
    $code | python -X utf8 - 2>&1 | Write-Host
}

# Chạy một câu
function Run-Question {
    param([string]$Question, [string]$Mode, [string]$RunDir = "")
    $timestamp = Get-Date -Format "HHmmss"
    if ($RunDir -eq "") {
        $RunDir = "results\live\tap_${Mode}_${timestamp}"
    }

    Write-Host "====== $Mode / $Question ======" -ForegroundColor Cyan
    Write-Host "Thư mục: $RunDir" -ForegroundColor Gray

    $args = @(
        "play_match.py", $Question,
        "--algorithm", "cpp",
        "--cpp-threads", "$CPP_THREADS",
        "--mode", $Mode,
        "--peer-dir",
        "--run-dir", $RunDir
    )

    & python -X utf8 @args
    return $?
}

Write-Host "Tập dượt thi hai máy" -ForegroundColor Green
Write-Host "======================" -ForegroundColor Green
Write-Host ""

# Practice
Write-Host "LẤY DANH SÁCH CÂU PRACTICE..." -ForegroundColor Cyan
$practice_qs = Get-Questions -Match $PRACTICE_MATCH -Type "practice"
Write-Host "Tìm được: $($practice_qs -join ', ')" -ForegroundColor Green
Write-Host ""

# Mock
Write-Host "LẤY DANH SÁCH CÂU MOCK..." -ForegroundColor Cyan
$mock_qs = Get-Questions -Match $MOCK_MATCH -Type "mock"
Write-Host "Tìm được: $($mock_qs -join ', ')" -ForegroundColor Green
Write-Host ""

$total_runs = $practice_qs.Count * 2 + $mock_qs.Count
$est_time_min = [math]::Ceiling($total_runs * 6)
Write-Host "Tổng cộng: $total_runs lần chạy, dự kiến ~$est_time_min phút ($([math]::Ceiling($est_time_min / 60)) giờ)" -ForegroundColor Magenta
Write-Host ""

# Chạy Practice 2 lần mỗi câu
Write-Host "CHẠY PRACTICE x2..." -ForegroundColor Green
$practice_success = 0
$practice_fail = 0
foreach ($q in $practice_qs) {
    for ($i = 1; $i -le 2; $i++) {
        Write-Host "[$i/2]" -ForegroundColor Gray -NoNewline
        if (Run-Question -Question $q -Mode "practice") {
            $practice_success++
        } else {
            $practice_fail++
            Write-Host "LỖI khi chạy $q lần $i" -ForegroundColor Red
        }

        if ($i -lt 2) {
            Write-Host "Chờ 5 giây rồi reset..." -ForegroundColor Gray
            Start-Sleep -Seconds 5
            Reset-PracticeQuestion -Question $q
            Start-Sleep -Seconds 2
        }
    }
    Write-Host ""
}

Write-Host "PRACTICE xong: $practice_success/$(($practice_qs.Count * 2)) thành công" -ForegroundColor Cyan
Write-Host ""

# Chạy Mock 1 lần mỗi câu
Write-Host "CHẠY MOCK x1..." -ForegroundColor Green
$mock_success = 0
$mock_fail = 0
foreach ($q in $mock_qs) {
    if (Run-Question -Question $q -Mode "timed") {
        $mock_success++
    } else {
        $mock_fail++
        Write-Host "LỖI khi chạy $q" -ForegroundColor Red
    }
    Write-Host ""
}

Write-Host "MOCK xong: $mock_success/$($mock_qs.Count) thành công" -ForegroundColor Cyan
Write-Host ""

# Tổng kết
Write-Host "======================" -ForegroundColor Green
Write-Host "TỔNG KẾT:" -ForegroundColor Green
Write-Host "  Practice: $practice_success thành công, $practice_fail lỗi (2 lần mỗi câu)"
Write-Host "  Mock: $mock_success thành công, $mock_fail lỗi (1 lần mỗi câu)"
Write-Host ""
if ($practice_fail -eq 0 -and $mock_fail -eq 0) {
    Write-Host "Tất cả xong!" -ForegroundColor Green
} else {
    Write-Host "Có lỗi, kiểm tra lại" -ForegroundColor Red
}
