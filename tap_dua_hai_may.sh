#!/bin/bash
# Tập dượt thi hai máy: 2 lần Practice + 1 lần Mock

PRACTICE_MATCH=${1:-"28"}
MOCK_MATCH=${2:-"14"}
CPP_THREADS=${3:-3}
PYTHON=python3

cd "$(dirname "$0")" || exit 1

echo "====== Tập dượt thi hai máy ======"
echo "Practice trận: $PRACTICE_MATCH"
echo "Mock trận: $MOCK_MATCH"
echo "Luồng C++: $CPP_THREADS"
echo ""

# Lấy danh sách câu
get_questions() {
    local match=$1
    $PYTHON -X utf8 phan_tich_map.py --danh-sach 2>/dev/null | \
        awk -v m="$match" '/== Trận/ { in_match=($0 ~ m); next } /^==/ { in_match=0 } in_match && /^  Q/ { print $1 }'
}

echo "Lấy danh sách câu..."
PRACTICE_QS=($(get_questions "$PRACTICE_MATCH"))
MOCK_QS=($(get_questions "$MOCK_MATCH"))

echo "Practice: ${PRACTICE_QS[@]}"
echo "Mock: ${MOCK_QS[@]}"
echo ""

TOTAL=$((${#PRACTICE_QS[@]} * 2 + ${#MOCK_QS[@]}))
EST_MIN=$((TOTAL * 6))
echo "Tổng: $TOTAL lần chạy, dự kiến ~$EST_MIN phút"
echo ""

# Reset Practice câu
reset_practice() {
    local q=$1
    echo "  Reset $q..."
    $PYTHON -X utf8 - "$q" <<'EOF' 2>/dev/null
import sys; sys.path.insert(0, 'src')
from hexudon.live_api import LiveAPI, resolve_game_id
api = LiveAPI('.env')
game_id = resolve_game_id(api, sys.argv[1], practice=True)
result = api.request('POST', '/api/game/practice/reset', body={'game_id': game_id})
print(f'  OK: {game_id}')
EOF
}

# Chạy một câu
run_question() {
    local q=$1
    local mode=$2
    local dir="results/live/tap_${mode}_$(date +%s)"

    echo "[$mode] $q (thư mục: $dir)"
    mkdir -p "$dir"

    $PYTHON -X utf8 play_match.py "$q" \
        --algorithm cpp \
        --cpp-threads "$CPP_THREADS" \
        --mode "$mode" \
        --run-dir "$dir" 2>&1 | tail -5

    return ${PIPESTATUS[0]}
}

# Chạy Practice 2 lần
echo "===== CHẠY PRACTICE x2 ====="
PRACTICE_OK=0
PRACTICE_FAIL=0
for q in "${PRACTICE_QS[@]}"; do
    for i in 1 2; do
        echo "[$i/2] $q"
        if run_question "$q" "practice"; then
            ((PRACTICE_OK++))
        else
            ((PRACTICE_FAIL++))
            echo "  LỖI!"
        fi

        if [ $i -lt 2 ]; then
            sleep 5
            reset_practice "$q"
            sleep 2
        fi
    done
done
echo "Practice: $PRACTICE_OK thành công, $PRACTICE_FAIL lỗi"
echo ""

# Chạy Mock 1 lần
echo "===== CHẠY MOCK x1 ====="
MOCK_OK=0
MOCK_FAIL=0
for q in "${MOCK_QS[@]}"; do
    if run_question "$q" "timed"; then
        ((MOCK_OK++))
    else
        ((MOCK_FAIL++))
        echo "  LỖI!"
    fi
done
echo "Mock: $MOCK_OK thành công, $MOCK_FAIL lỗi"
echo ""

# Tổng kết
echo "====== TỔNG KẾT ======"
echo "Practice: $PRACTICE_OK / $((${#PRACTICE_QS[@]} * 2)) thành công"
echo "Mock: $MOCK_OK / ${#MOCK_QS[@]} thành công"

TOTAL_OK=$((PRACTICE_OK + MOCK_OK))
TOTAL_RUN=$((${#PRACTICE_QS[@]} * 2 + ${#MOCK_QS[@]}))
if [ $TOTAL_OK -eq $TOTAL_RUN ]; then
    echo "✓ Tất cả xong!"
else
    echo "✗ Có $((TOTAL_RUN - TOTAL_OK)) lỗi"
fi
