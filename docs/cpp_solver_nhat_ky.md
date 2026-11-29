# Solver C++: số đo và ghi chép (25-27/11/2026)

Các số đo chi tiết, bộ đo nhiều loại map và các hướng đã thử, chuyển từ README cũ. Số liệu mới hơn nằm trong lịch sử commit của nhánh `cpp-solver`. Hướng dẫn chạy ở [huong_dan_setup/](../huong_dan_setup/).

## Kết quả (25/11/2026)

Có hai cách ra điểm, và chỉ cách thứ nhất dùng được khi thi:

| | Một lượt theo ngày (như khi thi) | Offline nhiều seed (chỉ Practice) |
|---|---|---|
| Cách chạy | mỗi ngày đọc trạng thái máy chủ, lập kế hoạch, nộp; không chạy lại | chạy cả 10 ngày trên máy (`hexudon solve`) với vài seed, nộp lượt tốt nhất |
| Dùng khi thi | **có** | **không**: trận có nhiều đội, phải nộp từng ngày, không biết trước kết quả |
| Ý nghĩa | sức thật của solver | mức trần may mắn của 3-4 lượt |

### Một lượt theo ngày (thước đo chính)

Bản thi hiện tại là `--auto 2` (mặc định của client). Solver tự xếp từng đề vào một trong hai loại:
- **Dễ**: D không bị đe doạ. Dùng cấu hình dễ (horizon 1, không giữ đường), C++ chạy 6 s/ngày, nộp bài cuối
  khoảng 5,5 s.
- **Khó**: nhiều ngày ngắn liền nhau hoặc ngưỡng tắc thấp. Dùng HARD và giữ đủ ngân sách thời gian. Cặp ngày
  ngắn liền nhau có khung do máy B tính; ở Practice một máy thì client tự tính trước ngày 1.

**Mock Contest trận 14** (8 câu; bộ đo một lượt, 7 luồng, 6 s/ngày; vòng thật Q03 ra đúng 868 như bộ đo).
DAU 2 là đội mạnh nhất từng gặp trên Mock. Trần là cận trên CP-SAT, không đạt được trọn vì trần bỏ qua
ràng buộc phủ đủ loại mỗi ngày.

| Câu | auto2 | % trần | DAU 2 | HARD cũ 22-25 s |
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
- **Thời gian phản hồi:** khoảng 55 s/vòng, tương đương DAU 2 (34-71 s).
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
- **Q4:** client tự tính khung cặp ngày 5-6 trước ngày 1. Các lượt có xe tiếp tế ở vị trí 4 được 320 (3/3);
  các lượt có xe tiếp tế ở vị trí 1 được 319 (2/2). `pick` (200 ms/ngày mô phỏng) chọn gần như ngẫu nhiên giữa các
  đội hình này, nên D của Q4 phụ thuộc vào đội hình được chọn.
- **Q1:** một lượt dao động 313-317. Cặp ngày 7-8 vừa ngắn vừa thiếu xăng, và khung không giúp được.
- **`pick` không còn trả đội hình toàn tuần tra khi không mô phỏng kịp lượt nào** (máy bận). Trước đây nó in
  `best 0,0,0,0,0` và client dùng luôn. Nay client chuyển sang bộ chọn Python.

**Khung cặp ngày (`pair_study`) mặc định không ràng buộc xăng** (2646da7). Lý do: khung chỉ để hướng đường đi,
còn solver `day` tự giữ xăng. Số đo một lượt, 22 s:

| Map | Khung không xăng | Khung có xăng | Không khung |
|---|---|---|---|
| m28_q4 | 320 / 320 | 319 | 319 |
| m28_q1 | 314 | - | 313-317 |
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
([THUAT_TOAN.md:152-157](../THUAT_TOAN.md#L152-L157)), nên điểm của họ trên bảng Practice không phải sức một lượt.
Máy chủ Practice hiện giữ các lượt `auto2` một lượt ở bảng trên.

### So sánh cũ

- Trước khi có solver C++, planner Python chỉ đạt Q1 304, Q2 319/477, Q3 317/445, Q4 314/398,
  Q5 318/431 (hạng 4-7). Planner này **mất D** trên mọi câu.
- **Giải đấu giả lập** (`experiments/tournament_sim.py`, 36 đội chung mặt đường; đội mình dùng `day`
  20 s/4 luồng, 35 bot dùng `tour` Python):

| Map | Đội mình | Bot giỏi nhất | Planner Python cũ (giải 50 đội trước đây) |
|---|---|---|---|
| Mock Q03 | **752 (80,9%)**, hạng 1/36 | 690 | 685 (73,7%) |
| Mock Q01 | **674 (86,7%)**, hạng 1/36 | 636 | 622 (80,1%) |

## Practice offline (chỉ Practice, không dùng khi thi)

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
| `p28` | như trận 28: mỗi điểm một loại, xăng ~100, ngày 64-112 bước, ngưỡng tắc 1/2 … 4/6 |
| `old` | như Practice cũ: loại trùng, xăng nhiều, ngày dài |
| `lowfuel` | bình xăng chỉ đủ ~1 ngày |
| `shortpair` | 2-3 ngày ngắn liền nhau, ngưỡng tắc thấp |
| `eight` | 7-8 xe, 40 loại |
| `big` | 80-100 điểm, > 64 loại |
| `small` | bản đồ 10-18 ô, 4-7 ngày |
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

## Đang làm / chưa xong

- **Q (đề dễ):** còn kém DAU 2 khoảng 1 suất mỗi ngày. Các biến thể đã thử đều kém cấu hình dễ gốc trên 17 map:
  - `--w-next`, `--horizon 2`, `--rcands 6`, `--w-fuelshort`, `--polish`;
  - portfolio hai máy;
  - đổi đội hình xe tiếp tế.

  Hướng đang thử là tìm kiếm nhiều ngày có cấu trúc khác, làm trong `cpp/hexudon_x.cpp`. Chỉ đưa vào bản thi khi
  một lượt trên 8 Mock + 5 Practice + bộ map khó không giảm U/D.
- **Vì sao DAU 2 hơn ở Mock Q03 (đêm 25-26/11).**
  - Map Mock của mỗi câu cố định qua mọi vòng.
  - DAU 1 là bot chơi mọi vòng, điểm phẳng; DAU 2 ít chơi, mỗi ngày ra cùng một giá trị ở các vòng khác nhau.
    Không thấy dấu hiệu học tăng cường.
  - Trần CP-SAT từng ngày (`experiments/mapbench/day_gap.py`) từ vị trí đầu ngày: mình 901, DAU 900, nên vị
    trí không kém.
  - DAU hơn ở lộ trình trong ngày dài khi bình xăng nhỏ (bình 161, đi đường tốn 2 xăng/ô, phải hẹn xe tiếp tế
    nhiều lần). Ví dụ ngày 7: DAU 116 (tối ưu), mình 113-115.
  - Đã thử và full-match nhiễu hoặc âm: seed lộ trình CP-SAT (bỏ qua xăng, quá chậm), `--rdv`/`--refpl`,
    `--root-bonus`, `--fuel-alloc`, `--hard-far`.
  - 6 s so với 20 s/ngày trên 8 Mock: 5591 so với 5588. Giữ 6 s.
- **Tối ưu theo ngày (26-27/11).** Đo trên trạng thái đầu ngày cố định, không qua cả trận.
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
- **Q1 (trận 28):** D 313-317. Cặp ngày 7-8 vừa ngắn vừa thiếu xăng.
- **Tập dượt hai máy thật qua LAN:** chưa làm, gồm máy B 16 luồng và thư mục chia sẻ. Đường chạy hai máy đã
  được diễn tập trên một máy (xem trên).
- **Theo dõi Mock:** `experiments/mock_loop.py` chơi liên tục, mặc định bản greedy điểm thấp để không lộ sức.
  `experiments/mock_harvest.py` ghi mọi vòng và từng ngày của mọi đội vào `results/mock_rounds/`.
