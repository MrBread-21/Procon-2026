# HEXUDON — nhánh `cpp-solver`

Nhánh này ghép **solver C++ của đội 62 (Phenikaa 2)** vào client thi Python của đội 61, để dùng khi thi
thật. Mỗi ngày client đọc trạng thái máy chủ, lập kế hoạch bằng C++ trong ~22–25 giây rồi nộp.
Nhánh tách từ `two_day` và **không merge** vào nhánh khác. Phần Python cũ (planner `tour`, simulator
đã đối chiếu với BTC, công cụ Practice) vẫn giữ nguyên, làm phương án dự phòng khi C++ lỗi.

> Luật xếp hạng: **U** (số loại udon cả trận) → **D** (tổng số loại thu được mỗi ngày) → **Q** (tổng
> suất) → thời gian phản hồi. Thiếu một loại trong một ngày là đứng dưới mọi đội đủ D.

## Kết quả (24/11/2026)

Có hai cách ra điểm, và chỉ cách thứ nhất dùng được khi thi:

| | Một lượt theo ngày (như khi thi) | Offline nhiều seed (chỉ Practice) |
|---|---|---|
| Cách chạy | mỗi ngày đọc trạng thái máy chủ, lập kế hoạch, nộp; không chạy lại | chạy cả 10 ngày trên máy (`hexudon solve`) với vài seed, nộp lượt tốt nhất |
| Dùng khi thi | **có** | **không**: trận có nhiều đội, phải nộp từng ngày, không biết trước kết quả |
| Ý nghĩa | sức thật của solver | mức trần may mắn của 3–4 lượt |

### Một lượt theo ngày (thước đo chính)

**Practice trận 28** chạy lại lúc 22:12 ngày 24/11, mỗi câu một lượt, một máy, không có máy B:
`play_match.py --algorithm cpp --mode practice --cpp-threads 7`, 26 s/ngày, ~5,5 phút/câu.

| Câu | U | D / 320 | Q | Ngày mất loại |
|---|---|---|---|---|
| Q1 | 32 | **313** | 387 | ngày 6, 7, 8: 30, 30, 29 |
| Q2 | 32 | 320 | 506 | |
| Q3 | 32 | 320 | 482 | |
| Q4 | 32 | **319** | 406 | ngày 5: 31 |
| Q5 | 32 | 320 | 445 | |

Q1 một lượt dao động **313–317** giữa các lần chạy (bộ đo cho 313, 314, 317). Theo
[THUAT_TOAN.md:157](THUAT_TOAN.md#L157), công thức của đội 62 chạy một lượt cũng chỉ ra 314–317.

**Bộ đo 41 map** (`experiments/mapbench/results/next22.txt`; mỗi map một lượt, 22 s/ngày, 7 luồng,
bài 10 ngày mất ~3 phút 40 giây): **33/41 map đạt D tối đa**. Các map chưa đạt:

| Map | D / tối đa | Lý do |
|---|---|---|
| real_m28_q1 | 314 / 320 | cặp ngày ngắn 7–8 + thiếu xăng; với ràng buộc xăng, không khung nào đủ bước |
| real_m28_q4 | 319 / 320 | ngày 5 (ngày ngắn): xe kết thúc ngày 4 sai chỗ |
| gen_p28_1 | 317 / 320 | ngày ngắn |
| gen_shortpair_0 | 314 / 320 | 3 ngày ngắn liền nhau |
| gen_shortpair_1 | 305 / 320 | `pair_study` thiếu 9–15 bước ngay cả khi đường thông, xăng đầy |
| gen_lowfuel_1 | 309 / 320 | bình xăng chỉ đủ ~1 ngày |
| edge_na1, edge_na3 | 21 / 160, 92 / 128 | bản đồ không cho phép: thiếu xăng, thiếu thời gian |

**Vì sao mất D ở ngày ngắn.** Ví dụ Q4 ngày 5: giải lại riêng ngày 5 từ trạng thái thật, kể cả khi cho
mọi xe đầy xăng và mọi đường thông, vẫn chỉ được 31. Như vậy xe đã đứng sai chỗ ngay từ cuối ngày 4. Lỗi
nằm ở kế hoạch của ngày trước ngày ngắn: kế hoạch đó chỉ tối đa điểm của chính ngày ấy. Một lượt khác
(`seedfix_q4`) kết thúc ngày 4 ở vị trí khác và ngày 5 đủ 32. Hướng sửa tiếp theo là thêm vào solver mục
tiêu vị trí xe cuối ngày trước ngày ngắn (mục [Đang làm](#đang-làm--chưa-xong)).

### Bảng Practice hiện tại (offline nhiều seed)

Máy chủ Practice đang giữ các kế hoạch tốt nhất từ những lượt `hexudon solve` offline. Các kế hoạch này
lưu ở `experiments/practice28/` và được nộp bằng `experiments/practice_submit.py`:

| Câu | D / Q | Hạng | Đội 62 (cũng offline nhiều seed) |
|---|---|---|---|
| Q1 | 316 / 368 | 1 / 10 | từng có 317 / 395 (seed 6 trong 3 seed), hiện không còn trên bảng |
| Q2 | 320 / 528 | 1 / 13 | 320 / 527 |
| Q3 | 320 / 491 | 1 / 12 | 320 / 488 |
| Q4 | 320 / 411 | 1 / 12 | 320 / 409 |
| Q5 | 320 / 459 | 1 / 12 | 320 / 455 (lượt tốt nhất trong 4 seed: 443 / 451 / 452 / 455) |

Bảng này **không** phản ánh sức thi. Cả mình và đội 62 đều chạy trọn trận offline rồi chọn lượt cao
nhất sau khi biết điểm ([THUAT_TOAN.md:152-157](THUAT_TOAN.md#L152-L157), [181](THUAT_TOAN.md#L181),
[194](THUAT_TOAN.md#L194)). Khi thi không làm được như vậy. Nhiều seed khi thi chỉ có thể dùng trong
**từng ngày**: nhiều luồng trong một máy, và máy B chạy cùng ngày với seed khác (portfolio, +~1,3 D/map).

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
- **Ngày ngắn**: solver luôn đặt trước đường cho ngày ngắn (`--auto 1` = HARD). Với cặp ngày ngắn liền
  nhau, máy B tính khung chung (`pair_study`, có ràng buộc xăng theo bình của đề) và gửi sang A trước
  hạn chót. Không kịp thì A tự đặt trước đường tuần tự.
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
- **Máy A** (4 nhân/8 luồng): lập kế hoạch và nộp bài mỗi ngày.
- **Máy B** (10 nhân/16 luồng): tính khung cặp ngày ngắn và giải song song mỗi ngày.

**Mạng.** Cả hai máy đều cần Internet. Máy B gọi máy chủ để đọc trạng thái, chỉ GET, nên máy B cũng cần
`.env`. Hai máy còn phải thấy nhau trong mạng LAN để máy B ghi được vào thư mục chia sẻ của máy A.
- Cắm mỗi máy vào một cổng của router hoặc **switch** (switch 5 cổng loại có nguồn).
- **Không dùng bộ chia RJ45 "2 ra 1" thụ động**: bộ này không phải switch, nên máy thứ hai thường không
  lên mạng.
- Mạng phòng thi có thể chặn các máy nhìn thấy nhau. Trước giờ thi, thử trên máy B: `ping MAY-A` rồi mở
  `\\MAY-A\live`.
- Nếu không được, máy A vẫn chạy bình thường một mình.

**Chia sẻ thư mục trên máy A.** Chạy PowerShell quyền admin, trước giờ thi, và chỉ cấp quyền cho tài
khoản Windows của máy B:

```powershell
New-Item -ItemType Directory -Force F:\Research\Procon2026\BTL_TTUD\results\live
New-SmbShare -Name live -Path F:\Research\Procon2026\BTL_TTUD\results\live -ChangeAccess "TEN-MAY-B\ten-tai-khoan"
```

Trên máy B, thử ghi bằng `New-Item \\MAY-A\live\thu.txt` rồi xoá file đó.

**Máy A** (chỉ một client cho mỗi đội/trận):

```powershell
python -X utf8 play_match.py ID_TRAN --algorithm cpp --mode timed --cpp-threads 7 --peer-dir
```

- `--peer-dir` không kèm giá trị nghĩa là đọc bài của máy B trong thư mục `cpp` của trận. Không có máy B
  thì bỏ cờ này.
- Thư mục làm việc: `results\live\<id trận>_<id đội>\cpp\`.
- Bị ngắt giữa chừng thì chạy lại đúng lệnh trên: client tiếp tục từ checkpoint.

**Máy B** (chỉ đọc, không nộp), chạy ngay khi có ID trận:

```powershell
$env:PYTHONPATH = "src"
python -X utf8 -m hexudon.machine_b ID_TRAN --dest "\\MAY-A\live\<id trận>_<id đội>\cpp" --portfolio
```

Máy B làm hai việc song song:
- **Khung cặp ngày ngắn**: tính trong luồng nền tới sát hạn chót, chừa 12 s.
- **Portfolio**: mỗi ngày đọc `state_XX.txt` của A, chạy `day` với seed 2 tới còn 4 s, rồi ghi
  `day_XX_seedB.txt` (ghi file `.tmp` rồi mới đổi tên).

**Quy tắc an toàn:**
- không reset trận chính thức;
- không chạy hai client nộp bài cho cùng một đội/trận;
- không đọc hoặc in token.

## Practice

Chạy theo ngày, như khi thi. Đề Practice chỉ có một đội, nên đường chỉ do xe mình làm tắc:

```powershell
python -X utf8 play_match.py Q1 --match 28 --algorithm cpp --mode practice --cpp-threads 7
```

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

- **Mục tiêu vị trí xe cuối ngày trước ngày ngắn.** Đây là chỗ còn mất D ở một lượt (Q1 ngày 6–8, Q4
  ngày 5, shortpair). Đánh giá bằng **một lượt** trên 5 câu và bộ 41 map, không bằng lượt tốt nhất.
- Q1 với ràng buộc xăng: không khung cặp ngày 7–8 nào vừa đủ bước vừa đủ xăng. Trần thực tế một lượt
  khoảng 315–317.
- Chưa tập dượt hai máy thật qua LAN, gồm máy B 16 luồng và thư mục chia sẻ.
- Mô hình đường của đội khác khi thi đông đội mới thử trên giải đấu giả lập, chưa có dữ liệu thật.
