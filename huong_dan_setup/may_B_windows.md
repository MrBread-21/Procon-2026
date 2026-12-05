# Thiết lập máy B (Windows) cho trận thi hai máy

Máy B là máy phụ: tính khung cho các cặp ngày ngắn và lập thêm bài bằng seed khác, rồi ghi file sang thư mục chia sẻ của máy A. Máy B **không bao giờ nộp bài**, chỉ đọc trạng thái trận (GET). Máy A chọn bài tốt hơn giữa hai máy rồi nộp. Nếu máy B hỏng hoặc mất kết nối, máy A tự chạy một mình sau khoảng 6 giây.

Làm xong mục 0 tới 6 trước ngày thi. Mục 7 là lệnh dùng khi thi.

## 0. Việc làm trước trên máy A

Máy A (máy nộp bài) chia sẻ thư mục `results\live` để máy B ghi bài sang. Trên máy A, mở **PowerShell quyền Admin** ở thư mục code và chạy:

```powershell
powershell -ExecutionPolicy Bypass -File experiments\lan\setup_a.ps1 -StaticIp 192.168.50.1
```

Script đặt IP tĩnh `192.168.50.1` cho cổng dây, mở tường lửa chia sẻ file, tạo tài khoản local `teamb` (hỏi mật khẩu) và chia sẻ thư mục thành `\\192.168.50.1\live`. Nếu cổng dây của máy A không tên là `Ethernet`, thêm `-Adapter "<tên cổng>"` (xem bằng `Get-NetAdapter`).

Sau đó gửi cho người dùng máy B, qua kênh riêng: **tên máy A** (lệnh `hostname`) và **mật khẩu `teamb`**. Sau trận, gỡ trên máy A bằng `Remove-SmbShare live -Force; Remove-LocalUser teamb`.

## 1. Cài phần mềm

1. **Git for Windows** (có kèm Git Bash): https://git-scm.com/download/win, cài mặc định.
2. **Python 3.10 trở lên**: https://www.python.org/downloads/. Khi cài, tích ô **Add python.exe to PATH**. Không cần cài thêm thư viện nào.
3. **Trình biên dịch GCC (winlibs)**: tải bản **UCRT, POSIX threads, x86_64** dạng zip ở https://winlibs.com, giải nén vào `C:\winlibs`, rồi thêm `C:\winlibs\mingw64\bin` vào biến môi trường `Path` (Start, gõ "environment variables", Path, New).

Mở **Git Bash** mới và kiểm tra:

```bash
git --version
python --version     # 3.10 trở lên
g++ --version        # phải hiện MinGW-W64 / winlibs
```

## 2. Lấy mã nguồn

Clone đúng repo chứa hướng dẫn này (URL ở nút **Code** trên trang GitHub của repo). Nếu repo riêng tư, tài khoản GitHub của máy này cần được thêm làm cộng tác viên.

```bash
cd /c
git clone <URL repo> BTL_TTUD
cd BTL_TTUD
git checkout cpp-solver
git log -1 --oneline   # commit mới nhất của nhánh cpp-solver
```

Trước ngày thi, cập nhật lại bằng `git pull` rồi build lại (mục 3).

## 3. Build solver

Trong Git Bash, ở thư mục `BTL_TTUD`:

```bash
bash cpp/build.sh
objdump -d cpp/hexudon.exe | grep -cE 'vmovdqa|vmovaps'   # phải ra 0
```

Lệnh build tạo `cpp/hexudon.exe`, `cpp/hexudon_big.exe` và `cpp/pair_study.exe`, tối ưu riêng cho CPU của máy này. Không chép file `.exe` từ máy khác sang. Nếu số đếm không ra 0 thì solver sẽ crash ngẫu nhiên; khi đó báo lại để kiểm tra.

## 4. Token

Tạo file `C:\BTL_TTUD\.env` với đúng một dòng:

```
HEXUDON_TOKEN=<token của đội>
```

Dùng cùng token với máy A. Token hết hạn sau khoảng một ngày, nên sáng ngày thi lấy token mới và thay ở **cả hai máy**. Không đưa file `.env` lên GitHub hay gửi qua nhóm chat công khai.

## 5. Nối dây LAN với máy A

Máy A dùng IP `192.168.50.1`, đã chạy `experiments\lan\setup_a.ps1` để chia sẻ thư mục `live` và tạo tài khoản `teamb`. Máy B dùng IP `192.168.50.2`.

Mở **PowerShell quyền Admin** trên máy B:

```powershell
Get-NetAdapter                       # xem tên cổng dây, thường là "Ethernet"
netsh interface ipv4 set address name="Ethernet" static 192.168.50.2 255.255.255.0
Get-NetConnectionProfile | Set-NetConnectionProfile -NetworkCategory Private
ping 192.168.50.1
```

Không đặt gateway cho cổng dây, để Internet vẫn đi qua Wi-Fi.

Đăng nhập thư mục chia sẻ của máy A, thay `<TENMAYA>` bằng tên máy A và nhập mật khẩu của `teamb`:

```powershell
net use \\192.168.50.1\live /user:<TENMAYA>\teamb /persistent:yes
echo test > \\192.168.50.1\live\b_test.txt
del \\192.168.50.1\live\b_test.txt
```

Ghi và xoá được file thử là xong.

Để khởi động lại máy không phải đăng nhập lại, lưu mật khẩu một lần (cửa sổ PowerShell thường, không phải Admin):

```powershell
cmdkey /add:192.168.50.1 /user:<TENMAYA>	eamb /pass:<mật khẩu teamb>
```

Vòng lặp máy B (`practice_loop_b.py`) báo `Không đọc được ...` mỗi 30 s nếu chưa đăng nhập được thư mục chia sẻ.

## 6. Chuẩn bị máy

- Cắm sạc. Chọn chế độ nguồn **Best performance / High performance**.
- Tắt chế độ ngủ khi cắm điện (PowerShell): `powercfg /change standby-timeout-ac 0`
- Windows Update: **Pause updates** 1 tuần trước ngày thi.
- Cho Windows Defender bỏ qua thư mục code (PowerShell quyền Admin), để solver khởi động không bị chậm:
  `Add-MpPreference -ExclusionPath C:\BTL_TTUD`
- Trong lúc thi, tắt các ứng dụng nặng: game, trình duyệt nhiều tab, phần mềm đồng bộ đám mây.

Kiểm tra trước trận, chỉ gửi GET, không nộp bài. Lệnh này kiểm tra token, độ trễ mạng và chạy thử solver 3 giây:

```powershell
cd C:\BTL_TTUD
python -X utf8 play_match.py --preflight --game-id <ID_TRAN> --algorithm cpp --cpp-threads 15
```

Kết quả cuối phải là `sẵn sàng` hoặc chỉ có cảnh báo đã hiểu rõ.

## 7. Khi thi

Mở PowerShell ở `C:\BTL_TTUD` **trước khi trận mở chọn xe**:

```powershell
cd C:\BTL_TTUD
$env:PYTHONPATH = "src"
python -X utf8 -m hexudon.machine_b <ID_TRAN> --dest "\\192.168.50.1\live\<ID_TRAN>_<ID_DOI>\cpp" --portfolio --threads 16
```

- `<ID_TRAN>` là game_id mà máy A dùng. `<ID_DOI>` là số đội trong token. Thư mục này trùng với thư mục `results\live\<ID_TRAN>_<ID_DOI>\cpp` mà máy A tạo; máy B tự chờ tới khi thư mục xuất hiện.
- `--threads 16`: dùng hết 16 luồng. Mặc định máy B chạy 3 seed song song, mỗi seed 5 luồng.
- Mỗi ngày log in một dòng `Portfolio ngày N: ...`. Dòng bắt đầu bằng `!!!` là lỗi cần báo ngay, ví dụ không ghi được sang máy A.
- Dừng: `Ctrl+C`. Nếu máy B bị tắt giữa trận, chạy lại **đúng lệnh trên**: máy B tự bỏ qua các ngày đã qua và tiếp tục.

Máy A chạy (để đối chiếu):

```powershell
python -X utf8 play_match.py <ID_TRAN> --algorithm cpp --cpp-threads 7 --peer-dir
```

## 8. Tập dượt bằng Practice

Practice không tính giờ, nên máy B cần thêm `--practice --practice-pairs`:

```powershell
python -X utf8 -m hexudon.machine_b <ID_PRACTICE> --dest "\\192.168.50.1\live\<ID_PRACTICE>_<ID_DOI>\cpp" --portfolio --practice --practice-pairs --threads 16
```

Máy A chạy với `--mode practice --peer-dir`. Chạy xong Practice thì reset câu đó trên website để không lộ điểm.

## 9. Sau trận

```powershell
net use \\192.168.50.1\live /delete
```
