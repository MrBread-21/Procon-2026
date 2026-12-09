# Thi bằng hai máy

Hướng dẫn từ đầu tới cuối cho trận thi chạy solver C++ trên hai máy. Cài đặt riêng cho máy B Windows ở [may_B_windows.md](may_B_windows.md).

## Phân vai

- **Máy A** (laptop 8 luồng): chọn xe, lập kế hoạch và **nộp bài** mỗi ngày. Đây là máy duy nhất nộp bài.
- **Máy B** (PC 16 luồng): tính khung cho các cặp ngày ngắn, và mỗi ngày giải cùng trạng thái với máy A bằng 3 seed khác (3 seed × 5 luồng). Bài được ghi vào thư mục chia sẻ của máy A. Máy B **không nộp**, chỉ gửi GET.
- Máy A chọn bài tốt hơn giữa hai máy rồi nộp.
- **Máy B không bắt buộc.** Không thấy máy B thì máy A tự chạy một mình (mục 6).

```
           máy chủ BTC (GET /day, POST actions)
                 ▲                     ▲ chỉ GET
                 │                     │
┌────────────────┴───────┐     ┌───────┴───────────────────┐
│ MÁY A: play_match.py   │     │ MÁY B: hexudon.machine_b  │
│  --algorithm cpp       │     │  --portfolio              │
│  --peer-dir            │ LAN │ - khung cặp ngày ngắn     │
│ - chọn xe, nộp bài     │◄────┤ - bài cùng ngày, seed khác│
│ - chọn bài A hoặc B    │     │ - không bao giờ nộp       │
└────────────────────────┘     └───────────────────────────┘
```

## Máy nào làm gì ở từng loại trận

|              | Practice                                                               | Mock contest                                                          | Thi chính thức                                        |
| ------------ | ---------------------------------------------------------------------- | --------------------------------------------------------------------- | ------------------------------------------------------- |
| Đặc điểm | một đội, không tính giờ, chạy lại được                      | tính giờ như thi, nhiều đội, điểm công khai                  | tính giờ, nhiều đội, **một lần duy nhất** |
| Dùng để   | đo điểm, tập dượt hai máy                                       | tập dượt đúng giờ giấc và thao tác ngày thi                 | lấy kết quả                                          |
| Máy A       | chạy client với `--mode practice`, nộp bài                       | chạy client với `--mode timed`, nộp bài                         | chạy client với `--mode timed`, nộp bài           |
| Máy B       | chạy `machine_b` thêm `--practice --practice-pairs`, không nộp | chạy `machine_b` như thi chính thức, không nộp                | chạy `machine_b`, không nộp                        |
| Sau trận    | **reset câu đó ngay** để không lộ điểm                  | không reset được; chỉ chạy bản đầy đủ khi cần tập dượt | không reset                                            |

Lệnh cụ thể (thay `ID_TRAN`, `ID_DOI`; máy B Windows chạy `$env:PYTHONPATH = "src"` trước):

**Practice**

```powershell
# máy A
python -X utf8 play_match.py ID_TRAN --algorithm cpp --mode practice --cpp-threads 7 --peer-dir
# máy B
python -X utf8 -m hexudon.machine_b ID_TRAN --dest "\\<IP máy A>\live\<ID_TRAN>_<ID_DOI>\cpp" --portfolio --practice --practice-pairs --threads 16
```

**Thi chính thức** (điền `HEXUDON_GAME_ID` và `HEXUDON_TEAM_ID` trong `.env` của cả hai máy; Mock thì gõ thêm ID sau `play_match.py` và `machine_b`)

```powershell
# máy B
python -X utf8 -m hexudon.machine_b --share "\\<IP máy A>\live" --portfolio --threads 16
# máy A
python -X utf8 play_match.py --algorithm cpp --mode timed --cpp-threads 7 --peer-dir
```

Ghi chú:

- Practice: máy A có thể dùng tên câu, ví dụ `Q4 --match 28`, kèm `--run-dir` để biết trước thư mục cho máy B (mục 8). ID Practice dạng `<game_id>:<ID_DOI>` thì trong `--dest` chỉ lấy phần `<game_id>` trước dấu `:`.
- Chỉ có máy A: thay `--peer-dir` bằng `--single-machine`, không chạy lệnh máy B.
- Mỗi đội/trận chỉ một máy chạy `play_match.py`. Máy B không bao giờ nộp bài.

## 1. Build trên mỗi máy

Cần Python 3.10 trở lên (không cần thư viện ngoài) và g++ 11 trở lên (Windows: winlibs MinGW-w64 UCRT). Mỗi máy tự build, không chép `.exe` sang máy khác:

```bash
bash cpp/build.sh
objdump -d cpp/hexudon.exe | grep -cE 'vmovdqa|vmovaps'   # phải ra 0
```

Lệnh build tạo `cpp/hexudon.exe`, `cpp/hexudon_big.exe` (đề hơn 64 điểm/loại, client tự chọn) và `cpp/pair_study.exe`. Trên Windows, `build.sh` đã có sẵn các cờ bắt buộc (`-static`, `-Wa,-muse-unaligned-vector-move`); thiếu chúng thì solver crash ngẫu nhiên giữa trận.

Token đặt trong file `.env` ở thư mục code, một dòng `HEXUDON_TOKEN=<token>`, **giống nhau ở cả hai máy**. Token hết hạn sau khoảng một ngày (lỗi `API HTTP 401`), nên sáng ngày thi lấy token mới và thay ở cả hai máy.

## 2. Cắm dây

Hai máy cần cùng lúc: **Internet** (cả hai đều gọi máy chủ BTC) và **thấy nhau trong mạng nội bộ** (máy B ghi file sang máy A).

- **Cách 1: cắm cả hai máy vào một switch** nối lên ổ mạng phòng thi (ở nhà: cùng router hoặc cùng Wi-Fi). Hai máy để IP tự động; `<IP máy A>` trong các lệnh dưới là IP cổng dây của máy A, xem bằng `ipconfig` (LAN của BTC cấp dạng `172.26.x.x`). Không dùng bộ chia RJ45 "2 ra 1" thụ động, vì nó không phải switch.
- **Cách 2 (dự phòng): dây LAN nối thẳng hai máy, Internet đi qua Wi-Fi hoặc điện thoại phát.** Dùng khi phòng thi chỉ cấp một IP mỗi ổ (`ipconfig` ra `169.254.x.x`). Đặt IP tĩnh cho **cổng dây**, để trống gateway:
  - máy A: `192.168.50.1`, mask `255.255.255.0`;
  - máy B: `192.168.50.2`, mask `255.255.255.0`.

  Khi đó `<IP máy A>` trong các lệnh dưới là `192.168.50.1`.
- **Cách 3: chỉ chạy máy A.** Mất khoảng 4-8 Q mỗi map so với hai máy.

Mang theo: switch, 3 dây LAN, bộ chuyển USB-LAN nếu laptop thiếu cổng, điện thoại phát Internet dự phòng.

## 3. Thiết lập máy A (một lần)

Mở PowerShell hoặc cmd bằng **Run as administrator**, rồi chạy:

```powershell
powershell -ExecutionPolicy Bypass -File "<thư mục code>\experiments\lan\setup_a.ps1" -StaticIp 192.168.50.1
```

Script làm các việc sau:

- đặt IP tĩnh cho cổng dây, không gateway (bỏ `-StaticIp` nếu dùng switch/router có DHCP; cổng không tên `Ethernet` thì thêm `-Adapter "<tên cổng>"`);
- đặt mạng Private, mở tường lửa cho chia sẻ file và ping;
- tạo tài khoản local `teamb` (hỏi mật khẩu);
- chia sẻ `results\live` thành `\\<IP máy A>\live`, cấp quyền ghi cho `teamb` ở cả share lẫn NTFS.

Gửi cho người dùng máy B qua kênh riêng: **tên máy A** (lệnh `hostname`) và **mật khẩu `teamb`**. Quên mật khẩu thì đặt lại: `net user teamb <mật khẩu mới>`. Sau trận, gỡ bằng `Remove-SmbShare live -Force; Remove-LocalUser teamb`.

## 4. Thiết lập máy B

**Windows:** làm theo [may_B_windows.md](may_B_windows.md).

**Linux:**

```bash
ip -br addr                     # tìm cổng dây (en..., eth...); NO-CARRIER = dây chưa thông
sudo nmcli con add type ethernet ifname <cổng dây> con-name lan50 ipv4.method manual \
    ipv4.addresses 192.168.50.2/24 ipv4.never-default yes ipv6.method ignore
sudo nmcli con up lan50
sudo apt install -y cifs-utils
sudo mkdir -p /mnt/live
sudo mount -t cifs //<IP máy A>/live /mnt/live -o username=teamb,domain=<TÊN-MÁY-A>,uid=$(id -u),gid=$(id -g),vers=3.0
```

Thiếu `domain=<TÊN-MÁY-A>` thì `mount` báo `mount error(13): Permission denied`. Máy B không vào được GitHub thì lấy code qua thư mục chia sẻ: trên máy A chạy `git bundle create results/live/btl_ttud.bundle cpp-solver`, trên máy B chạy `git clone -b cpp-solver /mnt/live/btl_ttud.bundle BTL_TTUD`, rồi build.

## 5. Kiểm tra trước giờ thi

Trên máy B (PowerShell), dùng IP thay cho tên máy:

```powershell
ipconfig                                              # cùng dải với máy A, không phải 169.254...
ping <IP máy A>                                     # phải có Reply
Test-NetConnection <IP máy A> -Port 445             # TcpTestSucceeded : True
New-Item "\\<IP máy A>\live\thu.txt"; Remove-Item "\\<IP máy A>\live\thu.txt"
Test-NetConnection hexudon.hairbui76.id.vn -Port 443  # ra được máy chủ BTC
```

Trên **cả hai máy**, chạy kiểm tra trước trận (chỉ gửi GET, không nộp): token còn hạn, độ trễ, solver chạy thử 3 giây.

```powershell
python -X utf8 play_match.py ID_TRAN --preflight --algorithm cpp --mode timed
```

| Triệu chứng                         | Nguyên nhân thường gặp                                 | Sửa                                                      |
| ------------------------------------- | ----------------------------------------------------------- | --------------------------------------------------------- |
| `ping` hết giờ                    | mạng máy A là Public, tường lửa chặn                 | chạy lại `setup_a.ps1`                                |
| `ipconfig` ra `169.254.x.x`       | phòng chỉ cấp một IP, hoặc dây/switch chưa nối lên | dùng cách 2 ở mục 2                                   |
| ping được nhưng cổng 445 hỏng   | chưa mở tường lửa chia sẻ file                        | chạy lại `setup_a.ps1`                                |
| `New-Item` báo Access denied       | sai tài khoản, hoặc thiếu quyền NTFS                   | `net use \\<IP máy A>\live /user:<TÊN-MÁY-A>\teamb` |
| Linux `mount error(13)`             | sai mật khẩu hoặc thiếu `domain=`                     | đặt lại mật khẩu `teamb`, thêm `domain=`        |
| Ethernet Disconnected, `NO-CARRIER` | dây chưa cắm chặt hoặc hỏng                           | cắm lại tới khi đèn cổng sáng, thử dây khác     |
| máy B không ra Internet             | điền gateway cho cổng dây                               | xoá gateway của cổng dây                              |

## 6. Chạy khi thi

**Máy B** chạy trước, ngay khi có ID trận (chạy trước hay sau máy A đều được):

```powershell
# Windows
$env:PYTHONPATH = "src"
python -X utf8 -m hexudon.machine_b --share "\\<IP máy A>\live" --portfolio --threads 16
```

```bash
# Linux
PYTHONPATH=src python3 -X utf8 -m hexudon.machine_b --share /mnt/live --portfolio
```

**Máy A** (chỉ một client nộp bài cho mỗi đội/trận):

```powershell
python -X utf8 play_match.py --algorithm cpp --mode timed --cpp-threads 7 --peer-dir
```

- ID trận và mã đội lấy từ `.env` (`HEXUDON_GAME_ID`, `HEXUDON_TEAM_ID`). Gõ ID ngay sau `play_match.py` hoặc `machine_b` thì dùng ID đó.
- Thử lệnh thi trên Mock: điền ID câu Mock vào `HEXUDON_GAME_ID`, thêm `--wait-open` vào lệnh máy A rồi bật cả hai máy lúc nào cũng được. Máy A tự chờ vòng mới của câu đó mở chọn xe rồi vào (mỗi câu mở 10 phút một lần), máy B tự chờ máy A. Thi thật không dùng `--wait-open`: bật sớm thì client tự chờ trận mở, vào muộn vẫn chơi tiếp.
- Thư mục làm việc của máy A là `results\live\<ID_TRAN>_<ID_DOI>\cpp\`; máy B ghi đúng vào thư mục này và tự chờ tới khi thư mục xuất hiện.
- Bị ngắt giữa chừng thì chạy lại **đúng lệnh cũ**: máy A tiếp tục từ checkpoint, máy B bỏ qua các ngày đã qua.
- Chắc chắn không có máy B: ở máy A thay `--peer-dir` bằng `--single-machine`.

Máy B làm ba việc song song:

- **Khung cặp ngày ngắn:** tính trong nền tới sát hạn chót, chừa 12 s.
- **Portfolio:** mỗi ngày đọc `state_XX.txt` của máy A, chạy `day` với 3 seed song song, ghi bài tốt nhất vào `day_XX_seedB.txt` (ghi `.tmp` trước rồi đổi tên). Máy B dừng lúc còn 3 s trước hạn ngày; máy A chốt bài lúc còn 2 s. Khi máy A giải trước ngày sau, trạng thái của ngày sau xuất hiện trong ngày hôm trước và máy B dừng trước lúc ngày đó mở. **Máy B phải chạy code mới (`git pull`)**, code cũ không biết hạn này nên bài máy B tới muộn và không được dùng (máy A vẫn chạy bình thường).
- **Nhịp tim:** mỗi giây ghi file `machine_b.alive` vào thư mục của máy A. Dòng log bắt đầu bằng `!!!` là lỗi cần xử lý ngay (ví dụ `!!! KHÔNG ghi được nhịp tim ...`).

## 7. Tự lùi về một máy

Máy A theo dõi `machine_b.alive`. Nội dung file không đổi trong 6 s thì máy A coi máy B đã mất.

| Tình huống                         | Máy A làm gì                                                                                         | Dòng log của máy A                                                        |
| ------------------------------------ | ------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------- |
| Chọn xe xong mà chưa thấy máy B | tự tính khung cặp ngày ngắn bằng nửa số luồng, như `--single-machine`                       | `KHÔNG thấy nhịp tim máy B lúc chọn xe xong, máy A tự tính khung` |
| Máy B mất giữa trận              | từ ngày kế tiếp thôi chờ bài B, tự tính các khung còn lại; khung máy B đã gửi thì giữ | `KHÔNG thấy nhịp tim máy B, máy A chạy như một máy`               |
| Máy B chạy lại                    | lại chờ và nhận bài B                                                                              | `máy B đang chạy`                                                       |

Bài của máy B bị bỏ (máy A nộp bài của mình) nếu bài đó lập từ trạng thái khác, sai số dòng, không hợp lệ theo simulator, hoặc tới muộn.

## 8. Tập dượt bằng Practice

Practice không tính giờ nên máy B cần `--practice --practice-pairs`. Ví dụ với câu Q4 của trận 28:

```powershell
# máy A
python -X utf8 play_match.py Q4 --match 28 --algorithm cpp --mode practice --cpp-threads 7 --peer-dir --run-dir results\live\tap_Q4
# máy B, chạy ngay khi máy A in game_id
$env:PYTHONPATH = "src"
python -X utf8 -m hexudon.machine_b <game_id> --dest "\\<IP máy A>\live\tap_Q4\cpp" --portfolio --practice --practice-pairs --threads 16
```

Lượt tập thành công khi `results\live\tap_Q4\cpp\` có file `day_XX_seedB.txt` cho từng ngày và log máy A có ngày chọn bài máy B. Chạy một máy thì thay `--peer-dir` bằng `--single-machine` và bỏ lệnh máy B.

**Chạy xong Practice thì reset câu đó trên website ngay**, để không lộ điểm cho đối thủ.

## Quy tắc an toàn

- Không reset trận chính thức.
- Không chạy hai client nộp bài cho cùng một đội/trận (máy B không bao giờ nộp).
- Không in token ra log, không đưa `.env` lên GitHub hay nhóm chat công khai.
