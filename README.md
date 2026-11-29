# HEXUDON — nhánh `cpp-solver`

Nhánh này ghép **solver C++ của đội 62 (Phenikaa 2)** vào client thi Python của đội 61, để dùng khi thi
thật. Mỗi ngày client đọc trạng thái máy chủ, lập kế hoạch bằng C++ trong ~22–25 giây rồi nộp.
Nhánh tách từ `two_day` và **không merge** vào nhánh khác. Phần Python cũ (planner `tour`, simulator
đã đối chiếu với BTC, công cụ Practice) vẫn giữ nguyên, làm phương án dự phòng khi C++ lỗi.

> Luật xếp hạng: **U** (số loại udon cả trận) → **D** (tổng số loại thu được mỗi ngày) → **Q** (tổng
> suất) → thời gian phản hồi. Thiếu một loại trong một ngày là đứng dưới mọi đội đủ D.

## Kết quả (25/11/2026)

Có hai cách ra điểm, và chỉ cách thứ nhất dùng được khi thi:

| | Một lượt theo ngày (như khi thi) | Offline nhiều seed (chỉ Practice) |
|---|---|---|
| Cách chạy | mỗi ngày đọc trạng thái máy chủ, lập kế hoạch, nộp; không chạy lại | chạy cả 10 ngày trên máy (`hexudon solve`) với vài seed, nộp lượt tốt nhất |
| Dùng khi thi | **có** | **không**: trận có nhiều đội, phải nộp từng ngày, không biết trước kết quả |
| Ý nghĩa | sức thật của solver | mức trần may mắn của 3–4 lượt |

### Một lượt theo ngày (thước đo chính)

Bản thi hiện tại là `--auto 2` (mặc định của client). Solver tự xếp từng đề vào một trong hai loại:
- **Dễ**: D không bị đe doạ. Dùng cấu hình dễ (horizon 1, không giữ đường), C++ chạy 6 s/ngày, nộp bài cuối
  khoảng 5,5 s.
- **Khó**: nhiều ngày ngắn liền nhau hoặc ngưỡng tắc thấp. Dùng HARD và giữ đủ ngân sách thời gian. Cặp ngày
  ngắn liền nhau có khung do máy B tính; ở Practice một máy thì client tự tính trước ngày 1.

**Mock Contest trận 14** (8 câu; bộ đo một lượt, 7 luồng, 6 s/ngày; vòng thật Q03 ra đúng 868 như bộ đo).
DAU 2 là đội mạnh nhất từng gặp trên Mock. Trần là cận trên CP-SAT, không đạt được trọn vì trần bỏ qua
ràng buộc phủ đủ loại mỗi ngày.

| Câu | auto2 | % trần | DAU 2 | HARD cũ 22–25 s |
|---|---|---|---|---|
| Q01 | **741** | 97,1% | 721 | 695 |
| Q02 | 761 | 96,8% | 767 | 703 |
| Q03 | 868 | 96,7% | 880 | 800 |
| Q04 | 737 | 97,1% | 741 | 686 |
| Q05 | 954 | 98,0% | 958 | 919 |
| Q06 | 889 | 94,7% | 891 | 815 |
| Q11 | 326 | 96,7% | 326 | 310 |
| Q18 | 314 | 96,3% | 316 | 305 |
| **Tổng** | **5590** | 96,7% | 5600 | 5233 |

- **U, D:** tối đa ở cả 8 câu, cho cả mình lẫn DAU 2.
- **Thời gian phản hồi:** khoảng 55 s/vòng, tương đương DAU 2 (34–71 s).
- **Khoảng cách còn lại với DAU 2:** khoảng +1 suất mỗi ngày, rải đều mọi ngày. So theo ngày ở Q03 (`harvest_days.jsonl`) thấy họ hơn
  +1 +1 +1 +2 0 −1 +2 +2 0 +3. Không chỗ nào dồn vào ngày ngắn.

**Practice trận 28** (25/11 tối, mỗi câu một lượt, `play_match.py --single-machine`, 7 luồng; đây là điểm máy chủ
đang giữ):

| Câu | Loại | U | D / 320 | Q | Lượt sáng 25/11 |
|---|---|---|---|---|---|
| Q1 | khó | 32 | **313** | 387 | 315 / 391 |
| Q2 | dễ | 32 | 320 | **520** | 320 / 515 |
| Q3 | khó | 32 | 320 | 477 | 320 / 475 |
| Q4 | khó | 32 | **319** | 404 | 320 / 406 |
| Q5 | dễ | 32 | 320 | **453** | 320 / 451 |

Ghi chú:
- **Q2, Q5 (sửa `coverMakespan`):** trước bản sửa, hai câu này có lúc bị xếp nhầm là khó và chỉ được 504 / 438.
  Nguyên nhân: ước lượng số bước phủ đủ loại (`--auto 2`) là SA chạy theo đồng hồ 400 ms; máy bận thì ra số lớn hơn
  (Q2: 53 lúc rảnh, 61 lúc bận, ngưỡng 55,5). Nay chạy 8 lượt × 500k vòng lặp rồi lấy min: kết quả tất định.
  Trên bộ map, chỉ 3 map vốn lật dễ/khó đổi sang luôn dễ (m28_q2, m28_q5, gen_eight_0); mọi map khó vẫn khó.
- **Q4:** client tự tính khung cặp ngày 5–6 trước ngày 1. Các lượt có xe tiếp tế ở vị trí 4 được 320 (3/3);
  các lượt có xe tiếp tế ở vị trí 1 được 319 (2/2). `pick` (200 ms/ngày mô phỏng) chọn gần như ngẫu nhiên giữa các
  đội hình này, nên D của Q4 phụ thuộc vào đội hình được chọn.
- **Q1:** một lượt dao động 313–317. Cặp ngày 7–8 vừa ngắn vừa thiếu xăng, và khung không giúp được.
- **`pick` không còn trả đội hình toàn tuần tra khi không mô phỏng kịp lượt nào** (máy bận). Trước đây nó in
  `best 0,0,0,0,0` và client dùng luôn. Nay client chuyển sang bộ chọn Python.

**Khung cặp ngày (`pair_study`) mặc định không ràng buộc xăng** (2646da7). Lý do: khung chỉ để hướng đường đi,
còn solver `day` tự giữ xăng. Số đo một lượt, 22 s:

| Map | Khung không xăng | Khung có xăng | Không khung |
|---|---|---|---|
| m28_q4 | 320 / 320 | 319 | 319 |
| m28_q1 | 314 | — | 313–317 |
| shortpair_0 | 311 / 314 | không khả thi | 313 |

**Bộ đo 41 map** (`experiments/mapbench/results/next22.txt`, HARD 22 s, 7 luồng, một lượt): 33/41 map đạt
D tối đa. Các map khó còn hụt: m28_q1 314, gen_p28_1 317, gen_shortpair_0 314, gen_shortpair_1 305,
gen_lowfuel_1 309. edge_na1 và edge_na3 thì bản đồ không cho phép đạt tối đa.

### Offline nhiều seed (chỉ Practice)

Các kế hoạch offline tốt nhất được lưu ở `experiments/practice28/`:

| Câu | Q1 | Q2 | Q3 | Q4 | Q5 |
|---|---|---|---|---|---|
| D / Q | 316 / 368 | 320 / 528 | 320 / 491 | 320 / 411 | 320 / 459 |

Nộp bằng `experiments/practice_submit.py`. Đội 62 cũng chạy offline nhiều seed rồi lấy lượt tốt nhất
([THUAT_TOAN.md:152-157](THUAT_TOAN.md#L152-L157)), nên điểm của họ trên bảng Practice không phải sức một lượt.
Máy chủ Practice hiện giữ các lượt `auto2` một lượt ở bảng trên.

### So sánh cũ

- Trước khi có solver C++, planner Python chỉ đạt Q1 304, Q2 319/477, Q3 317/445, Q4 314/398,
  Q5 318/431 (hạng 4–7). Planner này **mất D** trên mọi câu.
- **Giải đấu giả lập** (`experiments/tournament_sim.py`, 36 đội chung mặt đường; đội mình dùng `day`
  20 s/4 luồng, 35 bot dùng `tour` Python):

| Map | Đội mình | Bot giỏi nhất | Planner Python cũ (giải 50 đội trước đây) |
|---|---|---|---|
| Mock Q03 | **752 (80,9%)**, hạng 1/36 | 690 | 685 (73,7%) |
| Mock Q01 | **674 (86,7%)**, hạng 1/36 | 636 | 622 (80,1%) |

## Cách hệ thống chạy khi thi

```
           máy chủ BTC (GET /day, POST actions)
                 ▲                     ▲ chỉ GET
                 │                     │
┌────────────────┴───────┐     ┌───────┴───────────────────┐
│ MÁY A: play_match.py   │     │ MÁY B: hexudon.machine_b  │
│  --algorithm cpp       │     │  --portfolio              │
│  --peer-dir            │     │ - khung cặp ngày ngắn     │
│ 1. chọn xe: C++ pick   │     │   (pair_study, nền)       │
│ 2. prep: cache vùng    │◄────┤ - mỗi ngày đọc state_XX   │
│ 3. mỗi ngày:           │ LAN │   của A, chạy `day` seed 2│
│  - nộp nhanh tour Py   │     │   ghi day_XX_seedB.txt    │
│  - C++ `day` tới còn 3s│     │ - không bao giờ nộp       │
│  - chọn bài A hoặc B   │     └───────────────────────────┘
│    rồi nộp lại         │
└────────────────────────┘
```

- **Chọn xe** (cửa sổ 30 s): `hexudon pick` mô phỏng nhanh cả trận cho mọi đội hình có tối đa 2 xe
  tiếp tế, rồi xếp theo U → D → Q. Quá giờ hoặc lỗi thì dùng bộ chọn Python. Sát hạn thì chọn 1 xe tiếp tế.
- **Mỗi ngày**: client lấy trạng thái thật (vị trí, xăng, đường, loại đã phục vụ) và nộp ngay một bài
  nhanh bằng `tour` Python cho an toàn. Đồng thời client chạy `hexudon day` tới còn 3 s trước hạn, rồi nộp
  lại bài C++ nếu bài đó không mất loại so với bài nhanh. C++ lỗi hoặc quá giờ thì giữ bài nhanh.
- **Portfolio hai máy**: máy B giải cùng ngày đó từ đúng trạng thái máy A ghi ra, nhưng với seed khác.
  Máy A chọn bài tốt hơn theo U, D, rồi theo tiêu chí nhiều ngày. Bài của B sai trạng thái hoặc không
  hợp lệ thì bỏ. Đo 22 s/ngày trên 5 map khó × 2 seed: +1,3 D/map.
- **Dễ hay khó** (`--auto 2`, quyết định ngay trong cửa sổ chọn xe):
  - **Đề dễ**: cấu hình dễ, C++ 6 s/ngày (`--cpp-easy-seconds`, mặc định 6).
  - **Đề khó**: HARD, đặt trước đường cho ngày ngắn, giữ đủ ngân sách thời gian.
  - **Cặp ngày ngắn liền nhau**: máy B tính khung chung bằng `pair_study` (không ràng buộc xăng; đặt
    `HEXUDON_PAIR_FUEL=1` để bật) và gửi sang A trước hạn chót. Không kịp thì A tự đặt trước đường tuần tự.
- **Nhiều đội**: máy chủ chỉ trả trạng thái đường (0/1/2), không trả số lượt đi qua. Solver ước lượng
  lượt của đội khác từ trạng thái đường và lượt của chính đội mình trong 2 ngày gần nhất (client ghi
  trong checkpoint).

Thuật toán của solver (SA từng ngày, beam cuốn chiếu, đặt trước đường, khung cặp ngày ngắn) được đội 62
mô tả trong [THUAT_TOAN.md](THUAT_TOAN.md).

## Cài đặt và build

Cần Python ≥ 3.10 (luồng thi không cần gói ngoài) và g++ ≥ 11 (Windows: winlibs MinGW-w64 UCRT).

```bash
bash cpp/build.sh                      # tối ưu cho CPU máy đang build
ARCH=x86-64-v3 bash cpp/build.sh       # chạy được trên mọi máy có AVX2 (khi chép sang máy khác)
```

Lệnh build tạo ra ba file:
- `cpp/hexudon.exe`;
- `cpp/hexudon_big.exe`: cho đề tới 256 điểm/loại; client tự chọn file này khi đề có hơn 64 điểm;
- `cpp/pair_study.exe`.

File `.exe` không đưa vào Git: **mỗi máy tự build, và chỉ build bằng `cpp/build.sh`**. Script này lo ba
điểm bắt buộc trên Windows:
- **`-static`**: thiếu cờ này thì chương trình nạp `libstdc++`/`libwinpthread` của Git for Windows và hỏng
  heap ngẫu nhiên giữa trận (lỗi `c0000374`).
- **Bản vá `thread_local` cho MinGW**: đã có sẵn trong mã nguồn.
- **`-Wa,-muse-unaligned-vector-move`**: Windows chỉ căn stack 16 byte, còn GCC với AVX sinh lệnh đòi căn
  32 byte, gây crash ngẫu nhiên ở bất kỳ hàm nào.

Build xong, chạy lệnh sau để kiểm tra; kết quả phải là `0`:

```bash
objdump -d cpp/hexudon.exe | grep -cE 'vmovdqa|vmovaps'
```

Token đặt trong `.env` (không commit, không in ra log). Lệnh kiểm tra trước trận chỉ gửi GET:

```powershell
python -X utf8 play_match.py ID_TRAN --preflight --algorithm cpp --mode timed
```

## Ngày thi

**Phân vai:**
- **Máy A** (4 nhân/8 luồng): lập kế hoạch và **nộp bài** mỗi ngày. Đây là máy duy nhất nộp bài.
- **Máy B** (10 nhân/16 luồng):
  - tính khung cặp ngày ngắn;
  - giải song song mỗi ngày (3 seed × 5 luồng) và ghi bài vào thư mục chia sẻ của máy A.

  Máy B **không nộp**, chỉ gửi GET.
- **Máy B là phần thêm, không bắt buộc.** Nếu không thấy máy B, máy A tự chuyển về chạy một máy (xem mục 5).

### 1. Cắm dây

Hai máy cần có cùng lúc hai thứ:
- **Internet**: cả hai đều gọi máy chủ BTC, nên máy B cũng cần `.env`.
- **Thấy nhau trong mạng nội bộ**: máy B ghi file vào thư mục chia sẻ của máy A.

```
            ổ mạng phòng thi / router
                     │
              ┌──────┴──────┐
              │   SWITCH    │   switch 5 cổng loại có nguồn
              └──┬───────┬──┘
                 │       │
              máy A    máy B
```

- **Cách 1 (nên dùng): cắm cả hai máy vào một switch.**
  - Cắm switch lên ổ mạng của phòng. Ở nhà thì cắm cả hai vào router, hoặc cho cả hai vào cùng một Wi‑Fi.
  - Switch chuyển gói tin thẳng giữa hai cổng. Vì vậy A và B thấy nhau kể cả khi mạng phòng chặn các máy
    nhìn thấy nhau.
- **Không dùng bộ chia RJ45 "2 ra 1" thụ động.** Bộ này không phải switch, nên máy thứ hai thường không lên mạng.
- **Rủi ro ở phòng thi: mỗi ổ chỉ được cấp một IP.** Khi đó `ipconfig` trên máy thứ hai ra `169.254.x.x`, và máy
  đó không có Internet. Xử lý theo cách 2.
- **Cách 2: dây LAN nối hai máy, Internet đi đường khác.**
  - Nối dây thẳng A–B, hoặc qua một switch không nối lên đâu.
  - Internet đi qua Wi‑Fi phòng thi hoặc điện thoại phát.
  - Dây LAN thường là được, không cần dây chéo. Laptop không có cổng LAN thì dùng bộ chuyển USB–LAN.
  - Đặt IP tĩnh cho **cổng dây**: Settings → Network → Ethernet → IP assignment → Manual.
  - **Để trống gateway**, để Internet vẫn đi qua Wi‑Fi.
  - Máy A: IP `192.168.50.1`, mask `255.255.255.0`.
  - Máy B: IP `192.168.50.2`, mask `255.255.255.0`.
- **Cách 3: chỉ chạy máy A.** Không cần làm gì thêm: máy A chạy một mình được. So với hai máy, mất khoảng 4–8 Q
  mỗi map.

Mang theo: switch, 3 dây LAN, bộ USB–LAN nếu laptop thiếu cổng, và điện thoại phát Internet dự phòng.

### 2. Thiết lập máy A (một lần, cmd hoặc PowerShell **quyền admin**)

```
powershell -ExecutionPolicy Bypass -File "F:\Research\Procon2026\BTL_TTUD\experiments\lan\setup_a.ps1" -StaticIp 192.168.50.1
```

Script `experiments/lan/setup_a.ps1` làm các việc sau:
- đặt IP tĩnh cho cổng dây, không gateway (bỏ `-StaticIp` nếu dùng router/switch có DHCP);
- đặt mạng Private và mở tường lửa cho chia sẻ file và ping;
- tạo tài khoản local `teamb` (hỏi mật khẩu);
- chia sẻ `results\live` thành `\\<IP máy A>\live`, cấp quyền ghi cho `teamb` ở **cả share lẫn NTFS**.
  Thiếu quyền NTFS thì share vẫn cho vào, nhưng ghi file sẽ báo Access denied.

Lưu ý:
- Mở cửa sổ admin bằng chuột phải vào Command Prompt, chọn **Run as administrator**.
  Cửa sổ thường mở ở `C:\Users\...` là chưa có quyền admin.
- Trong cmd, `cd F:\...` không chuyển sang ổ F. Dùng đường dẫn đầy đủ như lệnh trên, hoặc `cd /d F:\...`.
- Dán **từng lệnh**, không dán kèm thông báo lỗi cũ, vì cmd sẽ chạy từng dòng đó như một lệnh.
- Quên mật khẩu `teamb` thì đặt lại: `net user teamb <mật khẩu mới>`.
- Cắm dây xong mà mạng dây là Public: tường lửa đã mở SMB cho cả Public. Muốn chắc hơn thì chạy
  `powershell -Command "Set-NetConnectionProfile -InterfaceAlias Ethernet -NetworkCategory Private"`.

**Máy B chạy Linux.** Đã thử thật ngày 27/11: server Ubuntu nối dây thẳng với laptop, Internet đi qua Wi‑Fi.

```bash
ip -br addr                     # tìm cổng dây (en..., eth...); NO-CARRIER = dây chưa thông
sudo nmcli con add type ethernet ifname <cổng dây> con-name lan50 ipv4.method manual \
    ipv4.addresses 192.168.50.2/24 ipv4.never-default yes ipv6.method ignore
sudo nmcli con up lan50
sudo apt install -y cifs-utils
sudo mkdir -p /mnt/live
sudo mount -t cifs //192.168.50.1/live /mnt/live -o username=teamb,domain=<TÊN-MÁY-A>,uid=$(id -u),gid=$(id -g),vers=3.0
```

- **Thiếu `domain=<TÊN-MÁY-A>` thì lệnh mount báo `mount error(13): Permission denied`.** `<TÊN-MÁY-A>` là tên máy
  Windows mà `setup_a.ps1` in ra, ví dụ `DESKTOP-ME2ISJ5`.
- Cài repo trên máy B mà không cần GitHub:
  1. Trên máy A, tạo bundle trong thư mục chia sẻ: `git bundle create results/live/btl_ttud.bundle cpp-solver`.
  2. Trên máy B: `git clone -b cpp-solver /mnt/live/btl_ttud.bundle BTL_TTUD`.
  3. Rồi build: `bash cpp/build.sh`. Đã chạy được với g++ 15 và Python 3.14.
- Token: chép `.env` từ máy A sang máy B qua thư mục chia sẻ, rồi chuyển hẳn khỏi thư mục chia sẻ:
  `mv /mnt/live/.env_for_b .env`.

### Máy B chạy Windows

Chi tiết từng bước ở [huong_dan_setup/may_B_windows.md](huong_dan_setup/may_B_windows.md). Tóm tắt:

1. **Cài phần mềm**: Git for Windows; Python 3.10 trở lên (tích **Add python.exe to PATH**); GCC winlibs bản UCRT,
   POSIX threads, x86_64, giải nén vào `C:\winlibs` và thêm `C:\winlibs\mingw64\bin` vào `Path`.
2. **Lấy code và build** (Git Bash). Clone đúng repo bạn đang xem (URL ở nút **Code** trên trang GitHub); repo
   riêng tư thì tài khoản GitHub của máy B cần là cộng tác viên.

   ```bash
   cd /c && git clone <URL repo> BTL_TTUD && cd BTL_TTUD
   git checkout cpp-solver
   bash cpp/build.sh
   objdump -d cpp/hexudon.exe | grep -cE 'vmovdqa|vmovaps'   # phải ra 0
   ```

   Tự build trên máy B, không chép `.exe` từ máy khác sang.
3. **Token**: tạo `C:\BTL_TTUD\.env` chứa một dòng `HEXUDON_TOKEN=<token của đội>`, cùng token với máy A.
4. **Mạng** (PowerShell quyền Admin): đặt IP tĩnh cho cổng dây, không gateway, rồi đăng nhập thư mục chia sẻ của
   máy A bằng tài khoản `teamb`:

   ```powershell
   netsh interface ipv4 set address name="Ethernet" static 192.168.50.2 255.255.255.0
   Get-NetConnectionProfile | Set-NetConnectionProfile -NetworkCategory Private
   net use \\192.168.50.1\live /user:<TÊN-MÁY-A>\teamb /persistent:yes
   ```

5. **Chuẩn bị máy**: cắm sạc, `powercfg /change standby-timeout-ac 0`, tạm dừng Windows Update, cho Defender bỏ
   qua thư mục code (`Add-MpPreference -ExclusionPath C:\BTL_TTUD`), tắt ứng dụng nặng trong lúc thi.

Sau đó kiểm tra mạng theo mục 3 và chạy theo mục 4 (lệnh PowerShell của máy B).

### 3. Test mạng trước giờ thi (trên máy B)

Dùng **IP** thay cho tên máy, vì ở phòng thi thường không tra được tên `MAY-A`.

```powershell
ipconfig                                              # máy B có IP thật, cùng dải với máy A (không phải 169.254...)
ping <IP máy A>                                       # phải có Reply
Test-NetConnection <IP máy A> -Port 445               # TcpTestSucceeded : True (cổng chia sẻ file)
New-Item "\\<IP máy A>\live\thu.txt"; Remove-Item "\\<IP máy A>\live\thu.txt"   # ghi và xoá được
Test-NetConnection hexudon.hairbui76.id.vn -Port 443  # máy B ra được Internet tới máy chủ BTC
```

Trên máy A, cũng chạy dòng cuối và lệnh kiểm tra trước trận (chỉ gửi GET):
`python -X utf8 play_match.py ID_TRAN --preflight --algorithm cpp --mode timed`.

**Token hết hạn sau khoảng một ngày** (lỗi `API HTTP 401: Unauthorized`). Sáng ngày thi, lấy token mới trên
website và dán vào `.env` của **cả hai máy**. Chạy `--preflight` trên từng máy để xem token còn hạn bao lâu.

| Triệu chứng | Nguyên nhân thường gặp | Sửa |
|---|---|---|
| `ping` hết giờ | mạng máy A là Public / tường lửa | chạy lại hai dòng đầu ở mục 2 |
| `ipconfig` ra `169.254.x.x` | phòng chỉ cấp một IP, hoặc dây/switch chưa nối lên | dùng cách 2 (IP tĩnh + Internet qua Wi‑Fi) |
| ping được nhưng cổng 445 hỏng | chưa mở nhóm tường lửa chia sẻ file | chạy `Enable-NetFirewallRule` ở mục 2 |
| `New-Item` báo Access denied | sai tài khoản, hoặc thiếu quyền NTFS | chạy lại `setup_a.ps1`; `net use ... /user:<TÊN-MÁY-A>\teamb` |
| Linux `mount error(13)` | sai mật khẩu hoặc thiếu `domain=` | `net user teamb <mật khẩu>` trên máy A; thêm `domain=<TÊN-MÁY-A>` |
| laptop báo Ethernet Disconnected, Linux `NO-CARRIER` | dây chưa cắm chặt hoặc dây hỏng | cắm lại tới khi nghe "tách", đèn cổng phải sáng; thử dây khác |
| máy B không ra Internet | dùng cách 2 mà điền gateway cho cổng dây | xoá gateway của cổng dây |

Để thử trọn vẹn hai máy trước ngày thi, chạy Practice với máy B thật (xem mục Practice bên dưới):
1. Q2 là đề dễ, để thử giờ giấc 6 s.
2. Q4 là đề khó, để thử khung cặp ngày.

### 4. Chạy khi thi

**Máy A** (chỉ một client cho mỗi đội/trận):

```powershell
python -X utf8 play_match.py ID_TRAN --algorithm cpp --mode timed --cpp-threads 7 --peer-dir
```

**Máy B** chạy ngay khi có ID trận, trước hay sau máy A đều được:

```powershell
$env:PYTHONPATH = "src"
python -X utf8 -m hexudon.machine_b ID_TRAN --dest "\\<IP máy A>\live\<id trận>_<id đội>\cpp" --portfolio --threads 16
```

Máy B chạy Linux, sau khi đã mount thư mục chia sẻ vào `/mnt/live` (mục 2):

```bash
cd ~/BTL_TTUD
PYTHONPATH=src python3 -X utf8 -m hexudon.machine_b ID_TRAN --dest /mnt/live/<id trận>_<id đội>/cpp --portfolio
```

- Thư mục làm việc của máy A là `results\live\<id trận>_<id đội>\cpp\`. Máy B ghi đúng vào thư mục đó.
- Bị ngắt giữa chừng thì chạy lại đúng lệnh cũ. Máy A tiếp tục từ checkpoint, máy B bỏ các ngày đã qua.
- **Chắc chắn không có máy B:** thay `--peer-dir` bằng `--single-machine`.

Máy B làm ba việc song song:
- **Khung cặp ngày ngắn**: tính trong luồng nền tới sát hạn chót, chừa 12 s.
- **Portfolio**: mỗi ngày đọc `state_XX.txt` của A, chạy `day` với 3 seed song song (`--portfolio-runs`, mặc định
  bằng số luồng chia 5). Bài tốt nhất được ghi vào `day_XX_seedB.txt`: ghi file `.tmp` trước rồi mới đổi tên.
  - Lúc đang tính khung cặp ngày, máy B chỉ chạy 1 seed.
  - Chạy tới khi còn 3 s trước hạn ngày (`--peer-margin`); máy A chốt bài ở 2 s trước hạn.
  - Đề dễ cũng chạy đủ thời gian của ngày (mặc định `--easy-seconds 0`). Nếu client đặt `--cpp-easy-seconds S` để
    nộp sớm thì máy B cần `--easy-seconds S` giống vậy.
- **Nhịp tim**: mỗi giây ghi file `machine_b.alive` vào thư mục của A.
  - Không ghi được (mất dây, mất quyền) thì in `!!! KHÔNG ghi được nhịp tim ...` mỗi 15 s và tự thử lại.
  - Lúc khởi động, nếu chưa ghi được vào `--dest`, máy B in `!!! Chưa ghi được vào ...` mỗi 10 s và chờ.

### 5. Tự động lùi về một máy

Máy A chạy với `--peer-dir` theo dõi file `machine_b.alive`. Nếu nội dung file không đổi trong 6 s, máy A coi máy B
đã mất.

| Tình huống | Máy A làm gì | Dòng log của máy A |
|---|---|---|
| Chọn xe xong mà chưa thấy máy B | tự tính khung cặp ngày ngắn bằng một nửa số luồng, đúng như `--single-machine` | `KHÔNG thấy nhịp tim máy B lúc chọn xe xong, máy A tự tính khung` |
| Máy B mất giữa trận | từ ngày kế tiếp, thôi chờ bài B và tự tính các khung cặp ngày còn lại; khung máy B đã gửi thì giữ | `KHÔNG thấy nhịp tim máy B, máy A chạy như một máy` |
| Máy B chạy lại | lại chờ và nhận bài B; khung đang tính trên A vẫn chạy tiếp | `máy B đang chạy` |

Bài của B bị bỏ, và A nộp bài của mình, nếu bài đó:
- lập từ trạng thái khác (mã băm không khớp);
- sai số dòng;
- không hợp lệ theo simulator;
- hoặc tới muộn.

Cả ba tình huống trong bảng đã được tập dượt trên Practice Q4. Lệnh tương ứng:
- máy B không chạy: `experiments/rehearse_timed.py --peer-no-b`;
- hai máy bình thường: `--machine-b-threads`;
- máy B chết giữa trận: `HEXUDON_B_DIE_AT=90`.

Kết quả nằm ở mục Kết quả.

**Quy tắc an toàn:**
- không reset trận chính thức;
- không chạy hai client nộp bài cho cùng một đội/trận (máy B không bao giờ nộp);
- không đọc hoặc in token.

## Practice

Chạy theo ngày, như khi thi. Đề Practice chỉ có một đội, nên đường chỉ do xe mình làm tắc:

```powershell
python -X utf8 play_match.py Q1 --match 28 --algorithm cpp --mode practice --cpp-threads 7 --single-machine
```
`--single-machine` ở Practice: trước ngày 1, client tính khung cho mọi cặp ngày ngắn bằng toàn bộ luồng, tối đa 240 s mỗi cặp. Đây là việc máy B làm khi thi.

Thử Practice với portfolio hai máy qua LAN. Đây là bài diễn tập trước ngày thi: Q2 là đề dễ, Q4 là đề khó.

```powershell
# máy A
python -X utf8 play_match.py Q2 --match 28 --algorithm cpp --mode practice --cpp-threads 7 --single-machine --peer-dir --run-dir results\live\lan_Q2
# máy B, chạy ngay khi máy A in game_id
$env:PYTHONPATH = "src"; python -X utf8 -m hexudon.machine_b <game_id> --dest "\\<IP máy A>\live\lan_Q2\cpp" --portfolio --practice
```

Lượt thử thành công khi:
- `results\live\lan_Q2\cpp\` có file `day_XX_seedB.txt` cho từng ngày;
- log của máy A có ngày chọn nguồn B.

Chạy B trên cùng máy với A:
- thêm `--threads 4` cho B và `--cpp-threads 4` cho A;
- dùng `--dest results\live\lan_Q2\cpp`.

Practice báo hạn ngày bằng 0, nên máy B cần `--practice` để lập bài theo `daySeconds`. Lượt 25/11, Q4: 320/405.

Practice là tất định, nên có thể chạy cả trận offline rồi nộp. Cách này không dùng được khi thi:

```powershell
# 1. chạy offline (đề C++: lấy problem.txt trong results\live\<id>_<đội>\cpp\ của một lượt trước)
cpp\hexudon.exe solve problem.txt out\q1.txt --kinds 0,0,1,0,0 --threads 8 --contest 1 --seed 5 `
  --rbeam 3 --rcands 4 --rdepth 2 --rkeep 2 --reserve 1 --pair pair78.txt
# 2. kiểm tra bằng simulator Python và nộp (chỉ nộp khi hơn máy chủ)
python -X utf8 experiments/practice_submit.py Q1=out\q1.txt --match 28 --dry-run
python -X utf8 experiments/practice_submit.py Q1=out\q1.txt --match 28 --save experiments/practice28
```

`practice_submit.py` làm ba việc:
- mô phỏng lại kế hoạch trên config tải từ máy chủ;
- chỉ reset và nộp khi điểm mô phỏng hơn điểm đang có;
- đối chiếu trạng thái máy chủ trước mỗi ngày, lệch thì dừng.

## Bộ đo nhiều loại map

Để không tối ưu theo riêng map Practice, bộ đo gồm 41 map:
- 5 đề trận 28;
- 17 map cũ (Practice và Mock 46 đội);
- 16 map sinh theo từng tình huống có thể mất D;
- 3 map biên.

| Nhóm | Tình huống |
|---|---|
| `p28` | như trận 28: mỗi điểm một loại, xăng ~100, ngày 64–112 bước, ngưỡng tắc 1/2 … 4/6 |
| `old` | như Practice cũ: loại trùng, xăng nhiều, ngày dài |
| `lowfuel` | bình xăng chỉ đủ ~1 ngày |
| `shortpair` | 2–3 ngày ngắn liền nhau, ngưỡng tắc thấp |
| `eight` | 7–8 xe, 40 loại |
| `big` | 80–100 điểm, > 64 loại |
| `small` | bản đồ 10–18 ô, 4–7 ngày |
| `crowd` | như `p28` nhưng 46 đội |
| `edge_na*` | biên: thiếu xăng, thiếu thời gian |

```powershell
python -X utf8 experiments/mapbench/make_maps.py --seeds 2                 # sinh map
python -X utf8 experiments/mapbench/features.py                           # đặc trưng độ khó D
# một lượt theo ngày, đúng đường đi khi thi (bài 10 ngày ~3 phút 40 giây ở 22 s/ngày)
python -X utf8 experiments/mapbench/run_day_bench.py --bin cpp/hexudon.exe --budget 22 --threads 7 `
  --kinds-from experiments/mapbench/results/final22.json --tag ten_lan_do
# giải lại một ngày từ trạng thái thật với xăng đầy / đường thông, để biết cái gì chặn D
python -X utf8 experiments/mapbench/diagnose_days.py <thư mục lượt day> 5 --budget 22 --threads 7
```

Kết quả nằm trong `experiments/mapbench/results/`. `final22` và `next22` là hai lượt đủ 41 map ở 22 s/ngày.
Lượt `next22` có bản sửa "một gốc" (8a593e7): +5 D trên 3 map khó, không map nào giảm D. Bản sửa chỉ
kích hoạt 3 ngày, đều trên map đã đủ D, nên phần tăng là dao động giữa các lượt.

Tập dượt với máy chủ giả theo thời gian thật, và giải đấu giả lập chung mặt đường với các bot:

```powershell
python -X utf8 experiments/rehearse_timed.py --config experiments/mapbench/maps/real_m28_q4.json --day-seconds 12 --algorithm cpp --cpp-threads 4
python -X utf8 experiments/tournament_sim.py M_Q01 --bots 10 --cpp-bin cpp/hexudon.exe --our-seconds 8
```

## Cấu trúc nhánh

| Đường dẫn | Nội dung |
|---|---|
| `cpp/hexudon.cpp` | solver: `solve` (cả trận offline), `day` (một ngày từ trạng thái máy chủ), `pick`, `prep`, `pairs`, `check` |
| `cpp/pair_study.cpp`, `cpp/build.sh` | khung cặp ngày ngắn; build |
| `src/hexudon/cpp_bridge.py` | ghi đề/trạng thái, gọi `day`/`pick`/`prep`/`pairs`, kiểm tra bằng simulator Python |
| `src/hexudon/live.py` | client thi; `--algorithm cpp` (nộp nhanh rồi nộp lại bài C++), `--peer-dir` |
| `src/hexudon/machine_b.py` | máy B: khung cặp ngày ngắn và portfolio |
| `experiments/mapbench/` | bộ đo 41 map, chẩn đoán từng ngày, kết quả |
| `experiments/practice_submit.py`, `experiments/practice28/` | nộp kế hoạch offline lên Practice; các kế hoạch đang có trên máy chủ |
| `experiments/rehearse_timed.py`, `experiments/tournament_sim.py` | tập dượt và giải đấu giả lập |
| `THUAT_TOAN.md` | thuật toán của solver (đội 62) |
| `src/hexudon/{tour,simulator,model,...}.py` | planner và simulator Python (phần cũ, dự phòng) |

Tài liệu phần Python cũ: [docs/auto_submit.md](docs/auto_submit.md), [docs/tour_planner.md](docs/tour_planner.md),
[docs/simulation_conventions.md](docs/simulation_conventions.md), [docs/contest_day.md](docs/contest_day.md).

## Đang làm / chưa xong

- **Q (đề dễ):** còn kém DAU 2 khoảng 1 suất mỗi ngày. Các biến thể đã thử đều kém cấu hình dễ gốc trên 17 map:
  - `--w-next`, `--horizon 2`, `--rcands 6`, `--w-fuelshort`, `--polish`;
  - portfolio hai máy;
  - đổi đội hình xe tiếp tế.

  Hướng đang thử là tìm kiếm nhiều ngày có cấu trúc khác, làm trong `cpp/hexudon_x.cpp`. Chỉ đưa vào bản thi khi
  một lượt trên 8 Mock + 5 Practice + bộ map khó không giảm U/D.
- **Vì sao DAU 2 hơn ở Mock Q03 (đêm 25–26/11).**
  - Map Mock của mỗi câu cố định qua mọi vòng.
  - DAU 1 là bot chơi mọi vòng, điểm phẳng; DAU 2 ít chơi, mỗi ngày ra cùng một giá trị ở các vòng khác nhau.
    Không thấy dấu hiệu học tăng cường.
  - Trần CP-SAT từng ngày (`experiments/mapbench/day_gap.py`) từ vị trí đầu ngày: mình 901, DAU 900, nên vị
    trí không kém.
  - DAU hơn ở lộ trình trong ngày dài khi bình xăng nhỏ (bình 161, đi đường tốn 2 xăng/ô, phải hẹn xe tiếp tế
    nhiều lần). Ví dụ ngày 7: DAU 116 (tối ưu), mình 113–115.
  - Đã thử và full-match nhiễu hoặc âm: seed lộ trình CP-SAT (bỏ qua xăng, quá chậm), `--rdv`/`--refpl`,
    `--root-bonus`, `--fuel-alloc`, `--hard-far`.
  - 6 s so với 20 s/ngày trên 8 Mock: 5591 so với 5588. Giữ 6 s.
- **Tối ưu theo ngày (26–27/11).** Đo trên trạng thái đầu ngày cố định, không qua cả trận.
  Công cụ: `experiments/mapbench/day_polish.py` và `replay_positions.py`.
  - **Ô cuối cố định:** giải lại chính xác bằng CP-SAT từng xe, rồi từng cặp xe, trên 74 ngày Mock.
    Chỉ được +1 và +3 suất. Với một xe, CP-SAT chứng minh lộ trình gốc đã tối ưu.
  - **Từ đúng vị trí đầu ngày của DAU 2** (vòng tốt nhất), bản chỉ tối đa hôm nay của mình vẫn kém họ:
    Q03 871/880, Q02 764/768, Q04 739/743, Q06 894/895.
  - **Ô cuối tự do:** giải lại chính xác một xe nâng Q03 lên 880 (bỏ qua xăng), khớp từng ngày với DAU 2.
    Tính xăng thật bằng simulator thì được 878.
  - **Chỗ hụt:** thứ tự ghé trong tour dài khoảng 26 điểm. Lời giải tốt hơn cần một chuỗi bước đổi; riêng từng
    bước không bước nào làm điểm tăng. Ví dụ trong `experiments/mapbench/polish_cases/`.
  - **Cả trận thì là nhiễu, nên không đưa vào bản thi:**
    - Hậu xử lý CP-SAT mỗi ngày (`run_day_bench --polish`): 5578/5567 và 5571/5583. Trong ngày luôn được +10/+11.
    - ILS trong solver (`hexudon_r --tourls`), 4 cặp seed: +23, +1, −4, 0.
    - Lợi khoảng +1 suất ở 13% số ngày là có thật, nhưng chìm trong nhiễu quỹ đạo của một trận.
  - **Cắt ngân sách để giảm thời gian phản hồi: không đáng.** 8 Mock, 7 luồng, 2 seed:
    2 s 5546/5550, 3 s 5556/5573, 6 s 5568/5580.
- **Diễn tập hai máy:** `experiments/rehearse_timed.py --machine-b-threads 4 --algorithm cpp` chạy máy B trong cùng
  tiến trình với máy chủ giả.
  - Practice Q4: khung gửi kịp, A chọn bài B 5/10 ngày.
  - Mock Q03 (dễ): A chốt khoảng 5,5 s, bài B tới muộn bị bỏ, không nộp lại muộn.
  - Practice không tính giờ nên máy B cần `--practice`.
- **Q1 (trận 28):** D 313–317. Cặp ngày 7–8 vừa ngắn vừa thiếu xăng.
- **Tập dượt hai máy thật qua LAN:** chưa làm, gồm máy B 16 luồng và thư mục chia sẻ. Đường chạy hai máy đã
  được diễn tập trên một máy (xem trên).
- **Theo dõi Mock:** `experiments/mock_loop.py` chơi liên tục, mặc định bản greedy điểm thấp để không lộ sức.
  `experiments/mock_harvest.py` ghi mọi vòng và từng ngày của mọi đội vào `results/mock_rounds/`.
