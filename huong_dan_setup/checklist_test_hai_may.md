# Checklist test hai máy

Lần đầu test máy A và máy B cùng chạy một trận. Làm theo thứ tự, kiểm tra dấu tích nếu pass.

## Trước buổi test (máy B: đồng đội, 1-2 ngày trước)

Làm theo [may_B_windows.md](may_B_windows.md) từ mục 1-6.

- [ ] **Mục 1: Cài phần mềm** - Git, Python 3.10+, GCC (winlibs UCRT x86_64)
  - Kiểm tra: `git --version`, `python --version`, `g++ --version`

- [ ] **Mục 2: Clone repo** - branch cpp-solver
  - `cd /c && git clone <URL> BTL_TTUD && cd BTL_TTUD && git checkout cpp-solver`

- [ ] **Mục 3: Build solver**
  - `bash cpp/build.sh`
  - Kiểm tra: `objdump -d cpp/hexudon.exe | grep -cE 'vmovdqa|vmovaps'` phải ra **0**

- [ ] **Mục 4: Token** - file `.env` trong `C:\BTL_TTUD\`
  - Một dòng: `HEXUDON_TOKEN=<token của đội>`
  - **Không** gửi file này qua nhóm chat; gửi riêng qua kênh khác

- [ ] **Mục 5: Nối dây LAN + IP tĩnh**
  - `ipconfig`: cổng dây phải có IP `192.168.50.2`, mask `255.255.255.0`, NO gateway
  - `ping 192.168.50.1`: phải có Reply (máy A đã chạy setup_a.ps1)
  - `Test-NetConnection 192.168.50.1 -Port 445`: TcpTestSucceeded = **True**

- [ ] **Mục 6: Chuẩn bị máy**
  - Cắm sạc, chế độ nguồn Best/High performance
  - `powercfg /change standby-timeout-ac 0` (tắt ngủ)
  - Windows Defender thêm ngoại lệ thư mục code
  - Tắt Windows Update (Pause 1 tuần)

---

## Lúc test (buổi hôm nay)

### 1. Kiểm tra cơ bản trước chạy

**Máy B** chạy:
```powershell
ipconfig                                       # cùng dải 192.168.50.x
ping 192.168.50.1                              # Reply (máy A)
Test-NetConnection 192.168.50.1 -Port 445      # TcpTestSucceeded: True
Test-NetConnection hexudon.hairbui76.id.vn -Port 443   # TcpTestSucceeded: True
New-Item "\\192.168.50.1\live\thu.txt"; Remove-Item "\\192.168.50.1\live\thu.txt"
```

**Dấu hiệu lỗi:**
| Triệu chứng | Nguyên nhân | Sửa |
|---|---|---|
| `ping` timeout | Máy A tường lửa chặn, dây chưa cắm chặt | Chạy lại `setup_a.ps1` trên máy A |
| Cổng 445 fail | SMB share chưa mở | Chạy `setup_a.ps1` trên máy A |
| `New-Item` Access denied | Sai tài khoản teamb | `net use \\192.168.50.1\live /user:<TÊN-MÁY-A>\teamb` |
| Không ra Internet | Cổng dây có gateway | Xoá gateway của cổng dây |

- [ ] `ipconfig` hiển thị `192.168.50.2`
- [ ] `ping 192.168.50.1` → Reply
- [ ] Cổng 445: TcpTestSucceeded = **True**
- [ ] hexudon.hairbui76.id.vn: TcpTestSucceeded = **True**
- [ ] Ghi/xoá file test được

---

### 2. Chạy preflight (kiểm tra token + solver)

**Trước:** xác định `ID_PRACTICE` (tên câu hoặc game_id) từ website Practice.

**Cả hai máy** chạy (máy A trước, máy B sau):
```powershell
python -X utf8 play_match.py ID_PRACTICE --preflight --algorithm cpp --mode timed --cpp-threads 7
```

**Kết quả mong đợi:**
```
Trận: ID_PRACTICE
Token còn: ...
Độ trễ: ...
Solver C++ chạy 3 giây
Kết quả: sẵn sàng (hoặc cảnh báo đã hiểu)
```

**Config trận từ máy chủ:**
```json
"daySeconds": [30, 30, ...],              // 10 ngày, mỗi ngày 30 giây
"agent_selection_time_limit": 30,         // mục pick 30 giây
"map": {...},                             // bản đồ
"players": 59                             // số đội trong trận
```

- [ ] **Máy A** preflight pass
- [ ] **Máy B** preflight pass
- [ ] Cả hai máy thấy **cùng config** (daySeconds, map size, số người chơi)

---

### 3. Tập dượt Practice hai máy

**Tiến hành:**

**Máy B** chạy trước:
```powershell
$env:PYTHONPATH = "src"
python -X utf8 -m hexudon.machine_b ID_PRACTICE --dest "\\192.168.50.1\live\<ID_PRACTICE>_<ID_DOI>\cpp" --portfolio --practice --practice-pairs --threads 16
```

Chờ máy B in ra dòng như:
```
Portfolio ngày 1: ...
Portfolio ngày 2: ...
```

**Máy A** chạy sau (ngay khi máy B chạy, hoặc sau khi thấy Portfolio):
```powershell
python -X utf8 play_match.py ID_PRACTICE --algorithm cpp --mode practice --cpp-threads 7 --peer-dir
```

**Log của máy A mong đợi:**
```
Thấy máy B: máy B đang chạy
Ngày 1: nộp bài [máy A hoặc máy B]
Ngày 2: nộp bài [máy A hoặc máy B]
...
Chọn xe xong: ...
Kết quả: D=..., Q=...
```

**Log của máy B mong đợi:**
```
Portfolio ngày 1: ...
Portfolio ngày 2: ...
...
Dừng khi còn 3 giây trước hạn
```

- [ ] Máy B chạy được `machine_b`, in `Portfolio ngày X`
- [ ] Máy A chạy được `play_match.py`, thấy máy B (`máy B đang chạy`)
- [ ] Cả hai chạy tới xong mà không lỗi
- [ ] Máy A nộp bài thành công (D + Q hiển thị)

**Nếu lỗi:**
| Dòng log | Nguyên nhân | Sửa |
|---|---|---|
| `!!! KHÔNG ghi được nhịp tim ...` | Máy B không ghi được file sang máy A | Kiểm tra SMB, password teamb |
| `KHÔNG thấy nhịp tim máy B` | Máy B chưa chạy hoặc mất kết nối SMB | Chạy lại máy B, kiểm tra dây LAN |
| Máy A nộp bài lỗi | Token hết, hoặc lỗi solver | Kiểm tra token trong .env, solver build |

---

### 4. Reset câu Practice

**Trên website** trận Practice ID_PRACTICE, click nút **Reset** cho câu đó.

- [ ] Câu reset thành công trên website (điểm quay về 0)

---

### 5. (Tuỳ chọn) Chạy Mock contest

Nếu muốn tập dượt với tính giờ như thi chính thức:

**Máy B:**
```powershell
python -X utf8 -m hexudon.machine_b ID_MOCK --dest "\\192.168.50.1\live\<ID_MOCK>_<ID_DOI>\cpp" --portfolio --threads 16
```

**Máy A:**
```powershell
python -X utf8 play_match.py ID_MOCK --algorithm cpp --mode timed --cpp-threads 7 --peer-dir
```

(Không reset Mock sau chạy; chỉ reset Practice)

- [ ] (Tuỳ chọn) Mock contest chạy xong, D + Q hiển thị

---

## Sau test

**Nếu lỗi nào:**
- [ ] Ghi lỗi (dòng log, dấu hiệu), gửi cho bạn (Claude Code)
- [ ] Nếu máy B hỏng, máy A có thể chạy một mình với `--single-machine` (mất ~4-8 Q mỗi map)

**Nếu hết test:**
- [ ] Hai máy đã sẵn sàng cho thi chính thức
- [ ] Trước ngày thi: `git pull` repo, build lại mỗi máy, lấy token mới

---

## Config trận thi chính thức (xác định trước)

Khi biết config trận chính thức, cập nhật đây:

| Tham số | Giá trị mong đợi | Thực tế thi |
|---|---|---|
| `daySeconds` | [30, 30, ...] (10 giá trị) | |
| `agent_selection_time_limit` | 30 | |
| Solver sẽ được | daySeconds - 4 (reserve) = **26 giây/ngày** | |
| Mục pick sẽ được | 30 - 4 = **26 giây** | |
| Số ngày | 10 | |
| Số đội | | |
| Bản đồ | 32x32 | |

