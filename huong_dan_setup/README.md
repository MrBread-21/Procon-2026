# Cài đặt và chạy solver C++ (một máy hoặc hai máy)

Mọi lệnh chạy trong thư mục code `BTL_TTUD`. Lệnh viết cho PowerShell (Windows); trên Linux đổi `python` thành `python3` và `\` trong đường dẫn thành `/`.

Chi tiết nối mạng hai máy và xử lý lỗi: [thi_hai_may.md](thi_hai_may.md). Cài máy B Windows từng bước: [may_B_windows.md](may_B_windows.md). Danh sách đánh dấu cho buổi test: [checklist_test_hai_may.md](checklist_test_hai_may.md).

## 1. Cài đặt

### Windows

1. Cài **Git for Windows** (có Git Bash) và **Python 3.10+** (tích ô *Add python.exe to PATH*).
2. Tải **winlibs GCC** bản UCRT, POSIX threads, x86_64 (https://winlibs.com), giải nén vào `C:\winlibs`, thêm `C:\winlibs\mingw64\bin` vào biến `Path`.
3. Trong Git Bash:

```bash
git clone <URL repo> BTL_TTUD
cd BTL_TTUD
git checkout cpp-solver
bash cpp/build.sh
objdump -d cpp/hexudon.exe | grep -cE 'vmovdqa|vmovaps'   # phải ra 0, khác 0 thì solver sẽ crash
```

### Linux

```bash
sudo apt install -y git python3 g++     # g++ 11 trở lên
git clone <URL repo> BTL_TTUD
cd BTL_TTUD
git checkout cpp-solver
bash cpp/build.sh
```

### Cả hai

- Tạo file `.env` trong `BTL_TTUD` với dòng `HEXUDON_TOKEN=<token>`. Không commit, không gửi qua nhóm chat. Token hết hạn thì lấy lại (lỗi `API HTTP 401`).
- Ngày thi: thêm vào `.env` của **cả hai máy** hai dòng `HEXUDON_GAME_ID=<ID trận>` và `HEXUDON_TEAM_ID=<mã đội>`, rồi chạy lệnh thi không cần gõ ID.
- Máy chủ thi khác máy chủ Practice/Mock: thêm `HEXUDON_BASE_URL=https://procon26.vku.edu` và `HEXUDON_CA_FILE=<đường dẫn đầy đủ tới procon26-ca.crt của BTC>` (máy chủ dùng chứng chỉ tự ký). Kiểm tra: `python -X utf8 play_match.py --inspect --algorithm cpp --mode timed` in ra `Đã đọc cấu hình ...` là được.
- Mỗi máy tự build, không chép file `.exe` từ máy khác.
- Cập nhật code: `git pull` rồi `bash cpp/build.sh` lại.
- Kiểm tra trước khi chạy (chỉ gửi GET, không nộp):

```powershell
python -X utf8 play_match.py --preflight --game-id ID --algorithm cpp --mode practice
```

## 2. Chạy một máy

Thời gian mỗi ngày và cửa sổ chọn xe lấy tự động từ config trận, không cần đặt. `--cpp-threads 7` cho máy 8 luồng (chừa 1 luồng cho client nộp bài); máy đang chạy việc nặng khác thì giảm xuống.

**Luyện (Practice):**

```powershell
python -X utf8 play_match.py Q1 --match 28 --algorithm cpp --mode practice --cpp-threads 7 --single-machine
```

**Mock và thi chính thức:**

```powershell
python -X utf8 play_match.py --algorithm cpp --mode timed --cpp-threads 7 --single-machine
```

## 3. Chạy hai máy

Máy A chọn xe và nộp bài; máy B chỉ tính thêm, không bao giờ nộp. Máy nào bật trước cũng được. Mất máy B thì máy A tự chạy một mình sau khoảng 6 giây.

**Chuẩn bị một lần:** `<IP máy A>` là IP cổng dây của máy A: nối thẳng hai máy bằng một dây thì là `192.168.50.1` (IP tĩnh); cắm chung switch vào LAN của BTC thì IP do LAN cấp tự động, xem bằng `ipconfig` trên máy A (ví dụ `172.26.9.69`).
- Máy A (Windows, PowerShell quyền Admin): `powershell -ExecutionPolicy Bypass -File experiments\lan\setup_a.ps1`, thêm `-StaticIp 192.168.50.1` nếu nối thẳng hai máy
- Máy B Windows: nối thẳng thì IP tĩnh `192.168.50.2`, cắm switch của BTC thì để IP tự động; rồi `net use \\<IP máy A>\live /user:<TENMAYA>\teamb /persistent:yes` (xem [may_B_windows.md](may_B_windows.md)).
- Máy B Linux: nối thẳng thì IP tĩnh `192.168.50.2`, cắm switch của BTC thì để IP tự động; rồi mount thư mục chia sẻ:

```bash
sudo apt install -y cifs-utils && sudo mkdir -p /mnt/live
sudo mount -t cifs //<IP máy A>/live /mnt/live -o username=teamb,domain=<TENMAYA>,uid=$(id -u),gid=$(id -g),vers=3.0
```

**Luyện (Practice).** Mỗi lượt dùng một tên `--run-dir` mới (`tap_Q1`, `tap_Q1_b`, ...), hai máy cùng tên:

```powershell
# máy A
python -X utf8 play_match.py Q1 --match 28 --algorithm cpp --mode practice --cpp-threads 7 --peer-dir --run-dir results\live\tap_Q1
# máy B Windows (game_id lấy từ dòng máy A in ra)
$env:PYTHONPATH = "src"
python -X utf8 -m hexudon.machine_b <game_id> --dest "\\<IP máy A>\live\tap_Q1\cpp" --portfolio --practice --practice-pairs --threads 16
```

```bash
# máy B Linux
PYTHONPATH=src python3 -X utf8 -m hexudon.machine_b <game_id> --dest /mnt/live/tap_Q1/cpp --portfolio --practice --practice-pairs
```

**Thi chính thức** (ID trận và mã đội lấy từ `.env`; thử trên Mock thì gõ thêm ID ngay sau `play_match.py` và `machine_b`):

```powershell
# máy A
python -X utf8 play_match.py --algorithm cpp --mode timed --cpp-threads 7 --peer-dir
# máy B Windows
$env:PYTHONPATH = "src"
python -X utf8 -m hexudon.machine_b --share "\\<IP máy A>\live" --portfolio --threads 16
```

```bash
# máy B Linux
PYTHONPATH=src python3 -X utf8 -m hexudon.machine_b --share /mnt/live --portfolio
```

Thử lệnh thi trên Mock: điền ID câu Mock vào `HEXUDON_GAME_ID`, thêm `--wait-open` vào lệnh máy A rồi bật cả hai máy lúc nào cũng được. Máy A tự chờ vòng mới của câu đó mở chọn xe rồi vào (mỗi câu mở 10 phút một lần), máy B tự chờ máy A. Thi thật không dùng `--wait-open`: bật sớm thì client tự chờ trận mở, vào muộn vẫn chơi tiếp.

## 4. Treo máy chạy liên tục

**Practice** (chơi lần lượt Q1 tới Q5, chơi xong lượt nào reset ngay; điểm ghi ở `results/practice_rounds/diem.txt`):

```powershell
# một máy
python -X utf8 experiments/practice_loop.py --threads 7
# hai máy: máy A
python -X utf8 experiments/practice_loop.py --peer --threads 7
# hai máy: máy B Windows
python -X utf8 experiments/practice_loop_b.py --share "\\<IP máy A>\live" --threads 16
```

```bash
# hai máy: máy B Linux
python3 -X utf8 experiments/practice_loop_b.py --share /mnt/live
```

**Mock** (thêm `--peer` ở máy A và chạy `practice_loop_b.py` ở máy B như trên để chơi hai máy; vào câu nào vừa mở bước chọn xe; điểm và hạng ghi ở `results/mock_rounds/rankings.txt`):

```powershell
python -X utf8 experiments/mock_loop.py --threads 7
```

Tuỳ chọn chung: `--rounds N` (dừng sau N lượt), `--questions Q1 Q3` (chỉ chơi các câu này). Không chạy hai vòng lặp cùng lúc trên một máy. `Ctrl+C` giữa lượt Practice thì câu đó chưa được reset, phải reset tay (mục 5).

## 5. Reset Practice

Chạy xong mỗi lượt Practice thì reset câu đó ngay để không lộ điểm. **Không bao giờ reset trận thi chính thức**, không reset khi client đang chạy.

```powershell
python -X utf8 -c "import sys; sys.path.insert(0,'src'); from hexudon.live_api import LiveAPI, resolve_game_id; api=LiveAPI('.env'); g=resolve_game_id(api,sys.argv[1],practice=True); print(api.request('POST','/api/game/practice/reset',body={'game_id':g}))" Q1
```

Kết quả đúng có dạng `{'ok': True, ...}`.

## 6. Lưu ý

- Mỗi trận chỉ **một** máy chạy `play_match.py`.
- Bị ngắt giữa trận thì chạy lại **đúng lệnh cũ**, client tiếp tục từ checkpoint.
- Mock chỉ vào được khi câu đang ở `selecting_agents` (xem bằng `python -X utf8 phan_tich_map.py --danh-sach`).
- Máy chủ BTC đặt trong LAN thì thêm `--base-url http://<IP>:<cổng>` cho cả `play_match.py` và `machine_b`.
- Trận tính giờ, đề dễ: client giải trước ngày sau trong ngày hôm trước và nộp ngay lúc ngày mở. Log bình thường là `Ngày N: máy chủ đã nhận bài giải trước (timed, khoảng 1s sau khi ngày mở ...)`. Dòng `trạng thái khác lúc chạy trước` nghĩa là dự đoán lệch (thường do đường tắc khác dự đoán), ngày đó tự chạy như cũ. Máy B cần code mới (`git pull`) để kịp góp bài khi giải trước.
