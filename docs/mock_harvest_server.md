# Thu kết quả Mock trên home server

## Cách nhanh nhất: một file `tools/mock_scan.py`

Chỉ cần chép đúng một file `tools/mock_scan.py` lên server. Script chỉ dùng thư viện chuẩn, Python ≥ 3.8, không cần repo.

```bash
mkdir ~/hexudon && cd ~/hexudon            # chép mock_scan.py vào đây
echo 'HEXUDON_TOKEN=<token của đội>' > .env && chmod 600 .env
python3 mock_scan.py                       # chạy, ghi vào ./mock_data/
python3 mock_scan.py --summary             # xem tổng kết theo câu/đội bất cứ lúc nào
```

Dữ liệu ghi vào `mock_data/`:
- `rounds.txt`: mỗi vòng một dòng, đọc trực tiếp được.
- `rounds.jsonl`: bảng điểm đầy đủ mỗi vòng, kèm xăng còn lại và xe tiếp tế của từng đội.
- `days.jsonl`: tổng suất, số loại và xăng của từng đội sau mỗi ngày.

Khi token hết hạn, script không dừng mà cứ 5 phút đọc lại `.env`. Chỉ cần thay token mới vào `.env`. Muốn chạy
cả ngày thì dùng systemd như phần dưới, thay `ExecStart` bằng `/usr/bin/python3 /home/ten-user/hexudon/mock_scan.py`.

Phần còn lại của tài liệu này nói về bản trong repo (`experiments/mock_harvest.py`). Bản đó tính thêm % Q so với
cận trên, nên cần cả thư mục `src/`.

`experiments/mock_harvest.py` theo dõi cả 8 câu của Mock Contest (trận 14) và ghi lại kết quả mọi vòng của mọi
đội, kể cả những vòng đội mình không chơi. Script chỉ gửi GET, không nộp bài và không cần C++. Vì vậy có thể
treo trên một máy chạy cả ngày mà không đụng đến client thi.

## Script ghi những gì

Mặc định ghi vào `results/mock_rounds/`; đổi thư mục bằng `--out`.

| File | Nội dung |
|---|---|
| `harvest.txt` | mỗi vòng có đội nộp bài một dòng: hạng, U/D/Q, % so với cận, thời gian phản hồi, xe tiếp tế; kèm các dòng `!!` cảnh báo token/mạng |
| `harvest.jsonl` | bảng điểm đầy đủ mỗi vòng, kèm xăng còn lại từng xe của mọi đội |
| `harvest_days.jsonl` | sau mỗi ngày: tổng suất, số loại, xăng của từng đội (để so theo ngày bằng `experiments/mapbench/compare_days.py`) |

Máy chủ không trả vị trí xe của đội khác, nên dữ liệu chỉ có điểm và xăng, không có lộ trình.

## Cài đặt

Cần Python ≥ 3.10 và không cần cài gói ngoài.

1. **Lấy mã nguồn.** Cách thứ nhất là `git clone` repo private (`kttt294/BTL_TTUD`, nhánh `cpp-solver`), cần
   quyền truy cập. Cách thứ hai là chép tay hai thứ, giữ đúng cấu trúc thư mục:
   - `src/hexudon/`
   - `experiments/mock_harvest.py`
2. **Tạo `.env`** cạnh thư mục `src/`, chứa một dòng:

   ```
   HEXUDON_TOKEN=<token của đội>
   ```

   Không commit file này, không gửi qua chat công khai. Trên Linux, đặt quyền chỉ chủ file đọc được:
   `chmod 600 .env`.
3. **Chạy thử 1 phút** để kiểm tra:

   ```bash
   python3 experiments/mock_harvest.py
   ```

   Thấy dòng `token còn X giờ` là đã đọc được token và kết nối được máy chủ.

## Chạy cả ngày

### Linux (systemd)

Tạo file `/etc/systemd/system/hexudon-harvest.service`. Sửa `User`, `WorkingDirectory` và đường dẫn python
cho đúng máy.

```ini
[Unit]
Description=HEXUDON Mock harvest (GET only)
After=network-online.target

[Service]
User=ten-user
WorkingDirectory=/home/ten-user/BTL_TTUD
ExecStart=/usr/bin/python3 -X utf8 experiments/mock_harvest.py
Restart=always
RestartSec=30

[Install]
WantedBy=multi-user.target
```

Bật dịch vụ và xem log:

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now hexudon-harvest
journalctl -u hexudon-harvest -f
```

### Linux (không dùng systemd)

```bash
nohup python3 -X utf8 experiments/mock_harvest.py > harvest_console.txt 2>&1 &
```

### Windows

Dùng Task Scheduler, chạy lúc khởi động máy:

```
python -X utf8 experiments\mock_harvest.py
```

Đặt "Start in" là thư mục repo.

## Token hết hạn

Token có hạn dùng, khoảng một ngày. Khi token sắp hết hoặc đã hết, script vẫn chạy tiếp:

- Còn dưới 30 phút: cứ 10 phút ghi một cảnh báo `!! token còn N phút` vào `harvest.txt`.
- Đã hết hạn, hoặc máy chủ trả 401/403: ghi cảnh báo, rồi cứ 5 phút đọc lại `.env` và thử lại.

Muốn chạy tiếp thì chỉ cần thay `HEXUDON_TOKEN` trong `.env` bằng token mới. Không cần khởi động lại script.

## Lưu ý

- **Không chạy `play_match.py` hoặc `mock_loop.py` trên home server** khi máy thi cũng đang chạy chúng. Mỗi
  câu chỉ được có một client nộp bài. Riêng `mock_harvest.py` chỉ đọc, nên chạy song song ở nhiều máy cũng không
  sao.
- **Tần suất gọi máy chủ:** khoảng 1 GET mỗi giây. Mỗi 8 giây hỏi 8 câu, cộng `/result` khi một vòng kết thúc.
  Đừng giảm `--every` xuống dưới 5.
- **Lấy dữ liệu về để phân tích:** chép thư mục `--out` từ server về máy làm việc, ví dụ bằng `scp` hoặc ổ chia sẻ.
