# HEXUDON — nhánh `cpp-solver`

Nhánh này ghép **solver C++ của đội 62 (Phenikaa 2)** vào client thi Python của đội 61,
để dùng khi thi thật: mỗi ngày đọc trạng thái máy chủ, lập kế hoạch bằng C++ trong ~25 giây, nộp.
Tách từ `two_day`, **không merge** vào nhánh khác. Phần Python cũ (planner `tour`, simulator đã đối
chiếu BTC, công cụ Practice) vẫn giữ nguyên và là phương án dự phòng khi C++ lỗi.

> Luật quan trọng nhất của đề: điểm xếp theo **U** (số loại udon cả trận) → **D** (tổng số loại mỗi
> ngày) → **Q** (tổng suất) → thời gian phản hồi. Thiếu một loại trong một ngày là tụt dưới mọi đội đủ D.

## Kết quả hiện tại (24/11/2026)

**Practice trận 28** (5 câu, mỗi điểm udon là một loại, xăng ~100, ngưỡng tắc tới 1/2), máy chủ chấm
khớp mô phỏng 100%. Chạy lại 24/11 22:12: **một lượt, một máy** (`play_match.py --algorithm cpp
--mode practice --cpp-threads 7`, 26 s/ngày, không máy B, không khung cặp ngày), mỗi câu ~5,5 phút:

| Câu | D / Q | Hạng | Đội đứng trên |
|---|---|---|---|
| Q1 | 313 / 387 | 2 / 10 | đội 85 (313 / 403) |
| Q2 | 320 / 506 | 4 / 14 | đội 62 527, đội 87 524, đội 40 520 |
| Q3 | 320 / 482 | 3 / 12 | đội 62 488, đội 87 486 |
| Q4 | 319 / 406 | 3 / 12 | đội 62 320, đội 87 320 |
| Q5 | 320 / 445 | 4 / 12 | đội 62 455, đội 87 455, đội 40 447 |

D mất ở Q1 ngày 6–8 (30, 30, 29) và Q4 ngày 5 (31): đều là ngày ngắn mà vị trí xe cuối ngày trước không
thuận (giải lại Q4 ngày 5 từ trạng thái thật với xăng đầy + đường thông vẫn 31). Lượt cũ có máy B
(khung cặp ngày, nhiều seed) đạt Q1 315/382, Q2 320/528, Q3 320/491, Q4 320/411, Q5 320/459 (hạng 1).

Trước khi có solver C++, planner Python chỉ đạt Q1 304, Q2 319/477, Q3 317/445, Q4 314/398, Q5 318/431
(hạng 4–7): **mất D** trên mọi câu, thêm thời gian hay đổi tham số đều không cứu được.


**Giải đấu giả lập** (`experiments/tournament_sim.py`, 36 đội chung mặt đường, ngưỡng quy đổi như 46 đội,
đường đông 30–56 ô/tắc 16–25 ô mỗi ngày; đội mình dùng `day` 20 s/4 luồng, 35 bot dùng `tour` Python):

| Map | Đội mình | Bot giỏi nhất | Planner Python cũ (giải 50 đội trước đây) |
|---|---|---|---|
| Mock Q03 | **752 (80,9%)**, hạng 1/36 | 690 | 685 (73,7%) |
| Mock Q01 | **674 (86,7%)**, hạng 1/36 | 636 | 622 (80,1%) |

**Bộ đo 38 map** (`experiments/mapbench`, 2 s/ngày): solver C++ ở 2 s/ngày đã ngang hoặc hơn kết quả
tối ưu cả đêm của planner Python trên map Practice cũ. Chi tiết ở mục [Bộ đo](#bộ-đo-nhiều-loại-map).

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

- **Chọn xe** (cửa sổ 30 s): `hexudon pick` mô phỏng nhanh cả trận cho mọi đội hình (≤ 2 xe tiếp
  tế), xếp theo U → D → Q. Quá giờ hoặc lỗi thì dùng bộ chọn Python; sát hạn thì 1 xe tiếp tế.
- **Mỗi ngày**: client lấy trạng thái thật (vị trí, xăng, đường, loại đã phục vụ), nộp ngay một bài
  nhanh bằng `tour` Python (an toàn), đồng thời chạy `hexudon day` tới còn 3 s trước hạn rồi nộp lại
  bài C++ nếu không mất loại so với bài nhanh. C++ lỗi/quá giờ thì giữ bài nhanh.
- **Portfolio hai máy**: máy B giải cùng ngày đó từ đúng trạng thái A ghi ra, seed khác; A chọn bài
  hơn theo (U, D, rồi tiêu chí nhiều ngày). Bài B sai trạng thái/không hợp lệ thì bỏ. Đo 22 s/ngày,
  5 map khó × 2 seed: +1,3 D/map (Q1 315 so với 313), B chỉ chạy 7 luồng trong phép đo.
- **Nhiều đội**: máy chủ chỉ trả trạng thái đường (0/1/2), không trả số lượt. Solver ước lượt của
  đội khác từ trạng thái đường và lượt của đội mình 2 ngày gần nhất (client ghi trong checkpoint).
- **Ngày ngắn**: solver luôn đặt trước đường cho ngày ngắn (`--auto 1` = HARD, +~1 D/lượt trên 8
  map). Cặp ngày ngắn liền nhau (ví dụ Q1 ngày 7–8): máy B tính khung chung (`pair_study`) và gửi sang
  A trước hạn chót; không kịp thì A tự đặt trước đường tuần tự.

Thuật toán của solver (beam cuốn chiếu, SA từng ngày, đặt trước đường, phân tích vì sao mất loại)
được đội 62 mô tả trong [THUAT_TOAN.md](THUAT_TOAN.md).

## Cài đặt và build

Cần Python ≥ 3.10 (không cần gói ngoài cho luồng thi) và g++ ≥ 11 (Windows: winlibs MinGW-w64 UCRT).

```bash
bash cpp/build.sh                      # tối ưu cho CPU máy đang build
ARCH=x86-64-v3 bash cpp/build.sh       # chạy được trên mọi máy có AVX2 (khi chép sang máy khác)
```

Tạo `cpp/hexudon.exe`, `cpp/hexudon_big.exe` (đề tới 256 điểm/loại; client tự chọn khi đề > 64
điểm) và `cpp/pair_study.exe`. **Bắt buộc `-static` trên Windows**: không có thì chương trình nạp
`libstdc++`/`libwinpthread` của Git for Windows và hỏng heap ngẫu nhiên giữa trận (lỗi `c0000374`).
Mã nguồn đã có bản vá `thread_local` cho MinGW. File `.exe` không đưa vào Git: **mỗi máy tự build**,
và chỉ bằng `cpp/build.sh`. Script có cờ `-Wa,-muse-unaligned-vector-move`, vì Windows chỉ căn stack
16 byte, còn GCC với AVX lại sinh lệnh đòi căn 32 byte, gây crash ngẫu nhiên ở bất kỳ hàm nào. Sau khi
build, kiểm tra bằng lệnh sau, kết quả phải là `0`:

```bash
objdump -d cpp/hexudon.exe | grep -cE 'vmovdqa|vmovaps'
```

Token đặt trong `.env` (không commit, không in ra log). Kiểm tra trước trận, chỉ gửi GET:

```powershell
python -X utf8 play_match.py ID_TRAN --preflight --algorithm cpp --mode timed
```

## Ngày thi

Phân vai: **máy A = máy 4 nhân/8 luồng** (lập kế hoạch và nộp mỗi ngày), **máy B = máy 10 nhân/
16 luồng** (khung cặp ngày ngắn + giải song song mỗi ngày). Hai máy cùng mạng LAN; trên máy A chia sẻ
thư mục `results\live` để máy B đọc trạng thái và ghi bài.

Chia sẻ thư mục trên máy A (PowerShell quyền admin, làm trước giờ thi, chỉ cấp quyền cho tài khoản
Windows của máy B):

```powershell
New-Item -ItemType Directory -Force F:\Research\Procon2026\BTL_TTUD\results\live
New-SmbShare -Name live -Path F:\Research\Procon2026\BTL_TTUD\results\live -ChangeAccess "TEN-MAY-B\ten-tai-khoan"
```

Trên máy B thử ghi: `New-Item \\MAY-A\live\thu.txt` rồi xoá. Không có mạng LAN thì máy B ghi vào thư mục
đồng bộ khác, miễn là máy A thấy file `pair_<a>_<b>.txt` trong thư mục `cpp` của trận trước hạn chót.

**Máy A** (một client duy nhất cho đội/trận):

```powershell
python -X utf8 play_match.py ID_TRAN --algorithm cpp --mode timed --cpp-threads 7 --peer-dir
```

`--peer-dir` (không giá trị) = đọc bài máy B trong thư mục `cpp` của trận. Không có máy B thì bỏ cờ
này (A vẫn chạy bình thường; có cờ mà B không ghi bài thì A cũng chỉ dùng bài của mình).
Thư mục làm việc của solver: `results\live\<id trận>_<id đội>\cpp\` (đề, trạng thái từng ngày, log,
cache, khung `pair_<a>_<b>.txt`, bài máy B `day_XX_seedB.txt`). Ngắt giữa chừng thì chạy lại đúng lệnh:
client tiếp tục từ checkpoint.

**Máy B** (chỉ đọc, không nộp), chạy ngay khi có ID trận:

```powershell
$env:PYTHONPATH = "src"
python -X utf8 -m hexudon.machine_b ID_TRAN --dest "\\MAY-A\live\<id trận>_<id đội>\cpp" --portfolio
```

Máy B: tính khung cho từng cặp ngày ngắn tới sát hạn chót (chừa 12 s) trong luồng nền, đồng thời mỗi
ngày đọc `state_XX.txt` của A, chạy `day` seed 2 tới còn 4 s và ghi `day_XX_seedB.txt` (.tmp rồi đổi
tên). Khi `pair_study` đang chạy, portfolio dùng `--portfolio-threads` (mặc định 1/3 số luồng), còn
lại dùng toàn bộ `--threads` (mặc định số luồng của máy).

Quy tắc an toàn: không reset trận chính thức; không chạy hai client nộp bài cho cùng đội/trận;
không đọc/in token.

## Practice

```powershell
# chạy theo ngày như khi thi (đề Practice: một đội, đường chỉ do xe mình)
python -X utf8 play_match.py Q1 --algorithm cpp --mode practice --cpp-threads 7
```

Practice là tất định (players = 1) nên có thể chạy cả trận offline bằng `cpp/hexudon.exe solve`
nhiều seed rồi nộp bài tốt nhất; plan đã kiểm tra nằm trong `results/cpp_solver/` (không commit).
Một client nộp mỗi trận; bài chỉ nộp khi máy chủ đang thấp hơn.

## Bộ đo nhiều loại map

Không tối ưu theo riêng map Practice: bộ đo gồm 5 đề trận 28, 17 map cũ (Practice và Mock 46 đội) và
16 map sinh theo từng tình huống có thể mất D:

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

```powershell
python -X utf8 experiments/mapbench/make_maps.py --seeds 2                 # sinh map
python -X utf8 experiments/mapbench/features.py                           # đặc trưng độ khó D
python -X utf8 experiments/mapbench/run_bench.py --bin cpp/hexudon.exe --day-ms 2000 --tag v0
python -X utf8 experiments/mapbench/run_day_bench.py --budget 2 --tag day  # đúng đường đi khi thi
```

Kết quả (`experiments/mapbench/results/`), v0 = solver gốc đội 62, 2 s/ngày, chưa có khung cặp ngày:

- Cấu hình **dễ** (`--horizon 1`) thắng cấu hình **khó** (`--reserve 1`) ở 32/36 map; tổng D mất
  68 so với 82, tổng Q +1126. Đặt trước đường không có khung cặp ngày không giúp D.
- D mất ở 12 map, tập trung ở hai nhóm: ngày ngắn nhất < ~0,92 × số bước tối thiểu để phủ mọi loại
  khi đường đông (`short_busy`, ngưỡng tắc thấp), và xăng chỉ đủ ~1 ngày (`fuel_days`).
- Ngày mất loại thường bắt đầu với một xe tuần tra gần cạn xăng: xe phải đi tìm xe tiếp tế trước.
- Bản gốc thoát lỗi với đề > 64 điểm; đã sửa bằng `hexudon_big.exe`.

Tập dượt thời gian thật với máy chủ giả, và giải đấu giả lập chung mặt đường với các bot:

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
| `src/hexudon/live.py` | client thi; `--algorithm cpp` (nộp nhanh rồi nộp lại bài C++) |
| `src/hexudon/machine_b.py` | máy B: khung cặp ngày ngắn |
| `experiments/mapbench/` | bộ đo 38 map, đặc trưng, kết quả |
| `experiments/rehearse_timed.py`, `experiments/tournament_sim.py` | tập dượt và giải đấu giả lập |
| `THUAT_TOAN.md` | thuật toán của solver (đội 62) |
| `src/hexudon/{tour,simulator,model,...}.py` | planner và simulator Python (phần cũ, dự phòng) |

Tài liệu phần Python cũ: [docs/auto_submit.md](docs/auto_submit.md), [docs/tour_planner.md](docs/tour_planner.md),
[docs/simulation_conventions.md](docs/simulation_conventions.md), [docs/contest_day.md](docs/contest_day.md).

## Đang làm / chưa xong

- Chọn tự động khó/dễ (`--auto 1`) đang chỉnh theo số liệu bộ đo; mặc định nên nghiêng về dễ.
- Giữ xăng cuối ngày cho xe tuần tra (đổ xăng qua đêm cùng ô xe tiếp tế) để không mất D ngày sau.
- Chưa đo trên máy 16 luồng thật; phân vai A/B ở trên cần xác nhận bằng một lượt tập dượt hai máy.
- Mô hình đường của đội khác khi thi đông đội mới thử trên giải đấu giả lập, chưa có dữ liệu thật.
