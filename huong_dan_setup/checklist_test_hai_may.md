# Checklist buổi test hai máy

Chi tiết từng bước ở [may_B_windows.md](may_B_windows.md) và [thi_hai_may.md](thi_hai_may.md). Ở đây chỉ là danh sách đánh dấu.

## Trước buổi test (máy B)

- [ ] Cài Git, Python 3.10+, winlibs GCC (UCRT, POSIX, x86_64), có trong `Path`
- [ ] Clone repo, `git checkout cpp-solver`, `bash cpp/build.sh`
- [ ] `objdump -d cpp/hexudon.exe | grep -cE 'vmovdqa|vmovaps'` ra `0`
- [ ] File `.env` có `HEXUDON_TOKEN=...`, cùng token với máy A, gửi riêng, không qua nhóm chat
- [ ] Nguồn: cắm sạc, High performance, `powercfg /change standby-timeout-ac 0`, tạm dừng Windows Update, thêm ngoại lệ Defender

## Máy A (một lần)

- [ ] `setup_a.ps1` bằng quyền Admin (nối thẳng hai máy thì thêm `-StaticIp 192.168.50.1`), xem `<IP máy A>` bằng `ipconfig`, gửi tên máy A và mật khẩu `teamb` cho máy B

## Lúc test: mạng (chạy trên máy B)

- [ ] Cổng dây: nối thẳng thì IP `192.168.50.2`, mask `255.255.255.0`, không gateway; cắm switch của BTC thì IP tự động cùng dải với máy A
- [ ] `ping <IP máy A>` có Reply
- [ ] `Test-NetConnection <IP máy A> -Port 445` ra `TcpTestSucceeded : True`
- [ ] `net use \\<IP máy A>\live /user:<TENMAYA>\teamb`, ghi và xoá được một file thử
- [ ] `Test-NetConnection procon26.vku.edu -Port 443` ra `True` (máy chủ thi; Practice/Mock cũ là `hexudon.hairbui76.id.vn`)

## Lúc test: preflight (cả hai máy, chỉ gửi GET)

```powershell
python -X utf8 play_match.py --preflight --game-id <ID_TRAN> --algorithm cpp --mode practice
```

- [ ] Máy A ra `sẵn sàng`
- [ ] Máy B ra `sẵn sàng`

Thời gian không cần đặt tay: client đọc `daySeconds` và `agent_selection_time_limit` trong config của trận. Với 30 s/ngày, bài nhanh có 26 s và solver C++ chạy tới còn 2 s trước hạn.

## Lúc test: một câu Practice hai máy

Thứ tự bật không quan trọng, máy B tự chờ thư mục của máy A.

```powershell
# máy A
python -X utf8 play_match.py Q1 --match 28 --algorithm cpp --mode practice --cpp-threads 7 --peer-dir --run-dir results\live\tap_Q1
# máy B
$env:PYTHONPATH = "src"
python -X utf8 -m hexudon.machine_b <game_id> --dest "\\<IP máy A>\live\tap_Q1\cpp" --portfolio --practice --practice-pairs --threads 16
```

- [ ] Máy B in `Portfolio ngày N: ...` mỗi ngày, không có dòng `!!!`
- [ ] Máy A không in `KHÔNG thấy nhịp tim máy B`
- [ ] Chạy hết 10 ngày, máy A in kết quả cuối
- [ ] **Reset câu đó ngay** (mục "Reset Practice" của [README.md](README.md)) để không lộ điểm
- [ ] Lần sau dùng `--run-dir` mới (ví dụ `tap_Q1_b`), cả hai máy đổi theo

Mỗi câu khoảng 5-6 phút. Năm câu, mỗi câu hai lượt, mất khoảng 1 giờ.

## Lúc test: Mock contest

Mock tự mở lại theo lịch của máy chủ. Chỉ chạy khi câu đang ở `selecting_agents` (xem bằng `python -X utf8 phan_tich_map.py --danh-sach`), dùng lệnh thi chính thức (`--mode timed`, máy B bỏ `--practice --practice-pairs`). Mock không reset được.

- [ ] Một câu Mock chạy trọn với hai máy

## Thử mất máy B

- [ ] Giữa một lượt Practice, tắt máy B (`Ctrl+C`): máy A in `KHÔNG thấy nhịp tim máy B, máy A chạy như một máy` và vẫn nộp đủ các ngày
- [ ] Bật lại đúng lệnh cũ ở máy B: máy A in `máy B đang chạy`
