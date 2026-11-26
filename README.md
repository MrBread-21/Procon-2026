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
- **Portfolio**: mỗi ngày đọc `state_XX.txt` của A, chạy `day` với seed 2, rồi ghi `day_XX_seedB.txt`
  (ghi file `.tmp` rồi mới đổi tên).
  - Đề khó: chạy tới còn 4 s trước hạn ngày.
  - Đề dễ: B đọc `cache.bin.mode` của A và dừng ở khoảng 4,8 s (`--easy-seconds`, mặc định 6, phải bằng
    `--cpp-easy-seconds` của client). A chờ bài B tới hết 6 s của mình rồi chọn bài tốt hơn.
  - Mỗi ngày B chạy nhiều seed song song (`--portfolio-runs`, mặc định số luồng // 5: 16 luồng là 3 seed × 5
    luồng), rồi gửi bài tốt nhất. Lúc đang tính khung cặp ngày thì chỉ chạy 1 seed.
  - Đo 8 Mock, 6 s, A seed 1/3: một máy 5567/5583, A + 1 seed B 5583/5589, A + 3 seed B 5601/5601 (+26 Q/lượt,
    D bằng). Chọn theo look tốt hơn chọn theo suất hôm nay (5589/5578).

**Quy tắc an toàn:**
- không reset trận chính thức;
- không chạy hai client nộp bài cho cùng một đội/trận;
- không đọc hoặc in token.

## Practice

Chạy theo ngày, như khi thi. Đề Practice chỉ có một đội, nên đường chỉ do xe mình làm tắc:

```powershell
python -X utf8 play_match.py Q1 --match 28 --algorithm cpp --mode practice --cpp-threads 7 --single-machine
```
`--single-machine` ở Practice: trước ngày 1, client tính khung cho mọi cặp ngày ngắn bằng toàn bộ luồng, tối đa 240 s mỗi cặp. Đây là việc máy B làm khi thi.

Thử Practice với portfolio hai máy (máy B chạy trên cùng máy hoặc máy khác, chia luồng):

```powershell
python -X utf8 play_match.py Q4 --match 28 --algorithm cpp --mode practice --cpp-threads 4 --single-machine --peer-dir --run-dir results\live\p2m_Q4
$env:PYTHONPATH = "src"; python -X utf8 -m hexudon.machine_b <game_id> --dest results\live\p2m_Q4\cpp --portfolio --threads 4 --practice
```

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
