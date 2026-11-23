# HEXUDON — ý tưởng giải thuật từ đầu đến cuối

## 1. Bài toán nhìn dưới góc tối ưu
- Lưới lục giác 32×32, 32 spot (mỗi spot 1 loại udon, tồn kho 5), 5 xe, 10 ngày, mỗi ngày 64–112 bước.
- Xếp hạng theo thứ tự: số loại trong cả trận → **D** = tổng số loại thu được mỗi ngày (tối đa 32×10 = 320) → **Q** = tổng số phần → thời gian phản hồi.
- Vì D xếp trước Q, mục tiêu chính là **ngày nào cũng ghé đủ 32 spot**. Q chỉ dùng để phân thắng thua khi bằng D.
- Mỗi ngày thực chất là bài toán định tuyến nhiều xe (team orienteering), nhưng có ba điểm đặc biệt:
  - chi phí đi phụ thuộc ô đang đứng;
  - xăng giới hạn, chỉ nạp được khi gặp xe tiếp tế;
  - đường bị đông/tắc theo lượng xe đi qua trong 2 ngày trước, nên **các ngày ràng buộc lẫn nhau**.
- Khi chỉ có 1 đội (practice), tình trạng đường chỉ phụ thuộc vào chính đội mình, nên trận đấu là **tất định**.

## 2. Simulator chính xác (nền móng)
- Port đúng thứ tự xử lý mỗi bước: trừ xăng (khi *hoàn tất* bước đi) → di chuyển → thu udon (theo số thứ tự xe) → tiếp xăng (cùng ô với xe tiếp tế) → cộng lượng xe trên ô đường.
- Hai hệ quả quan trọng của thứ tự này:
  - thu udon ở mọi frame t ≥ 1, nên kết thúc ngày trên một spot thì sáng hôm sau được tính thêm 1 phần;
  - tiếp xăng xảy ra ngay ở frame tới nơi.
- Kiểm chứng: nộp lên server, điểm 10/10 ngày khớp tuyệt đối với simulator. Vì vậy mọi kết quả `check` đều tin được.

## 3. Chọn loại xe (cửa sổ 30 s)
- Liệt kê mọi cấu hình có 0..2 xe tiếp tế (16 cấu hình với 5 xe).
- Mô phỏng cả trận cho từng cấu hình bằng chính bộ lập kế hoạch ở chế độ nhanh (0,3 s/ngày, 1 luồng/cấu hình, chạy song song, 3 seed).
- Xếp theo **trung bình** (distinct → D → Q). Không lấy lần chạy tốt nhất, vì dễ bị một lần may mắn đánh lừa.
- Kết quả trên 5 đề practice: **luôn là 1 xe tiếp tế**. Với 0 xe thì xe tuần tra hết xăng sau khoảng 2 ngày; với 2 xe thì chỉ còn 3 xe tuần tra, thiếu người phủ spot. Chọn xe nào làm tiếp tế thì chênh lệch nằm trong mức nhiễu.
- Phải gửi lựa chọn ngay trong cửa sổ, vì nếu cửa sổ đóng mà chưa chọn, server mặc định cả 5 xe là xe tuần tra.

## 4. Định tuyến và bảng khoảng cách
- **Dijkstra hai tiêu chí** trên lưới lục giác:
  - "nhanh": ít bước nhất, hoà thì ít xăng hơn;
  - "tiết kiệm xăng": ít xăng nhất, hoà thì ít bước hơn;
  - hoà nữa thì ưu tiên đường đi qua spot, để thu thêm udon dọc đường.
- **Tập điểm (node):** 32 spot, vị trí xuất phát của các xe, và 16 ô trung tâm dùng làm điểm hẹn.
- Với mỗi cặp node lưu sẵn: số bước, số xăng, tập spot đi qua, số bước nằm trên ô đường. Bảng được tính lại mỗi ngày theo tình trạng đường của ngày đó.
- **Cấm mềm:** cho phép cộng một khoản phạt vào thứ tự ưu tiên của Dijkstra khi đi trên các ô đường cần giữ cho ngày sau. Khoản phạt chỉ ảnh hưởng việc chọn đường, còn số bước và số xăng lưu trong bảng vẫn là giá trị thật.

## 5. Mô hình kế hoạch một ngày
- **Xe tuần tra:** một dãy điểm đến, mỗi điểm là một spot hoặc "hẹn gặp xe tiếp tế j".
- **Xe tiếp tế:** một dãy (điểm chờ, giờ rời).
- **Tính thời gian:** đi dọc dãy. Mỗi đoạn chọn đường nhanh nếu xăng còn đủ đi bằng đường tiết kiệm tới lần tiếp xăng kế tiếp; nếu không thì đi đường tiết kiệm xăng. Đến điểm hẹn sớm thì đứng chờ xe tiếp tế. Hết thời gian hoặc hết xăng thì cắt lộ trình tại đó.
- **Hàm điểm:** 1000 × số loại + 3000 × loại lần đầu có trong trận + số phần udon, cộng thêm các thưởng/phạt:
  - thưởng nhẹ khi xe kết thúc ngày đứng trên spot;
  - thưởng xăng cuối ngày nếu hôm sau là ngày ngắn;
  - phạt nặng nếu xe kết thúc ngày với không đủ xăng để tới được xe tiếp tế.
- **Đánh giá nhanh:** dùng bitmask và tra bảng, không phải mô phỏng từng bước. Khi chốt kế hoạch, dãy điểm đến được dịch ra lệnh 0–5 / chờ rồi chạy qua simulator chính xác. Lúc đó số liệu dự đoán khớp 100%.

## 6. Tìm kiếm trong một ngày
- **Simulated annealing** với các phép biến đổi: chèn / xoá / chuyển spot sang xe khác, đổi chỗ, 2-opt, or-opt, thay bằng spot lân cận, chèn hoặc xoá điểm hẹn, sửa lịch xe tiếp tế (đổi điểm chờ, giờ rời, thêm/bớt điểm dừng).
- **Phá-dựng lại:** xoá ngẫu nhiên một nhóm spot (theo vùng, theo xe, hoặc phần đuôi lộ trình), rồi chèn lại tham lam, ưu tiên các loại chưa ai ghé.
  - Bước chèn được ước lượng bằng tra bảng O(1), sau đó chỉ mô phỏng đầy đủ 12 ứng viên tốt nhất.
  - Thay đổi này giúp **nhanh hơn khoảng 10 lần** (khoảng 15 triệu vòng/ngày) và tăng trung bình +7 D khi thời gian ít.
- **Đa luồng:** 8–12 luồng chạy song song, mỗi luồng một seed và một cách khởi tạo khác nhau:
  - kế hoạch nhìn trước của hôm qua;
  - lộ trình hôm qua đi ngược lại ("con lắc");
  - lộ trình theo vùng;
  - chèn tham lam.

## 7. Nhìn trước nhiều ngày (vì tắc đường)
- **Horizon 2–3 ngày:** tối ưu hôm nay cùng với ngày mai (và ngày kia nếu sắp tới có ngày ngắn). Chỉ chốt hôm nay.
- **Dự báo tắc đường:** sau một lượt tối ưu, mô phỏng kế hoạch để biết lượng xe trên từng ô đường, tính tình trạng đường cho ngày sau, dựng lại bảng rồi tối ưu tiếp (3 vòng). Riêng bước này tăng trung bình **+3,5 D** trên Q1.
- **Beam cuốn chiếu** (đúng luật thi, vì mỗi ngày chỉ nộp ngày đó):
  - khoảng 45% thời gian sinh 4 ứng viên khác nhau cho hôm nay;
  - phần còn lại mở rộng từng ứng viên thêm 1–3 ngày bằng mô phỏng chính xác (kể cả tắc đường), mỗi tầng giữ 3 nhánh tốt nhất;
  - chọn ứng viên có nhánh tốt nhất. Kế hoạch ngày mai trong nhánh đó được dùng làm điểm khởi đầu cho hôm sau.

## 8. Phân tích cấu trúc: vì sao mất loại, và đặt trước đường
- **Chẩn đoán:** lấy đúng tình trạng đường của ngày 2, 7, 8 và cho xe xuất phát ở vị trí tối ưu, vẫn cần 70–78 bước để phủ 32 spot, vượt 64–66 bước có trong ngày. Vậy nguyên nhân là **lịch sử tắc đường**, không phải tìm kiếm kém.
- **Điều kiện cần:** nếu mọi ô đường đều thông thoáng, 4 xe chỉ cần 53–55 bước. Nếu mọi ô đường đều "đông", cần 71 bước. Vậy ngày ngắn bắt buộc phải có **đường thông thoáng**, tức là 2 ngày trước đó không xe nào đi qua.
- **Đặt trước đường:**
  - Với mỗi ngày ngắn, tìm cách chia vùng phủ đủ spot và ghi lại các ô đường nó cần.
  - Hai ngày trước đó bị phạt khi đi vào các ô này: phạt mạnh nếu ngày ngắn là ngày kế tiếp, phạt nhẹ nếu cách 2 ngày.
  - Ngày ngắn được gieo sẵn lộ trình theo vùng tương ứng.
  - Kết quả: ngày 2 đạt đủ 32 loại.
- **Cặp ngày ngắn liền nhau (7–8):** tối ưu chung hai cách chia vùng. Đường ngày 7 dùng sẽ thành "đông" vào ngày 8; xe bắt đầu ngày 8 đúng nơi kết thúc ngày 7; ngày 7 được chủ động tránh một số ô đường.
  - Tìm được lời giải 60/65 và 62/64 bước.
  - Lời giải này được đưa vào solver làm khung: cấm đường ở ngày 5–7, gieo lộ trình cố định ở ngày 7–8, và thưởng đầy xăng cuối ngày 6.
- **Xăng:** khi thêm ràng buộc mỗi xe đi hết 2 ngày chỉ với 1 bình (cho phép 1 xe tiếp xăng qua đêm), lời giải tốt nhất cần 61/65 và 64/64 bước nhưng vẫn **thiếu 15 đơn vị xăng**. Đây là lý do ngày 7–8 vẫn mất 1–2 loại.

## 9. Kết quả Q1 (đúng luật: 25 s/ngày, chốt từng ngày)
| Bước | D / Q |
|---|---|
| SA từng ngày, horizon 2 | 311–314 |
| + beam cuốn chiếu | 315 / 416 (đã nộp, server khớp 10/10 ngày) |
| + đặt trước đường cho ngày 2 | 316 |
| + khung cặp ngày 7–8, phạt theo khoảng cách | **317** / 395 |
| Đầu bảng trước đó (đội 85) | 313 / 403 |

Mức trần 320 chưa bị loại trừ về lý thuyết. Nhưng với 1 xe tiếp tế, cặp ngày 7–8 chưa có lời giải nào vừa đủ bước vừa đủ xăng, nên thực tế khó vượt 317–318.

## 10. Công cụ
- `solver/hexudon` — các chế độ `kinds` | `solve` | `bench` | `check`:
  - `--contest 1`: 25 s/ngày;
  - `--rbeam`: beam cuốn chiếu;
  - `--reserve 1`: đặt trước đường;
  - `--pair <file>`: khung cặp ngày ngắn;
  - `--threads 8`: số luồng.
- `tools/pair_study` — tối ưu chung cặp ngày ngắn, có ràng buộc xăng (`FUELCAP`, `EXEMPT1`).
- `tools/minmax_paths.py`, `tools/reserve_study.py` — phân tích khả thi, tính cận dưới số bước cần.
- `tools/submit.py` — nộp plan lên server và đối chiếu điểm từng ngày.

## 11. Quy trình chạy theo loại đề: "khó" (tối đa D) và "dễ" (tối đa Q)

### 11.1 Phân loại đề (làm trong cửa sổ chọn xe)
Tính 3 chỉ số:
1. **Ngày ngắn**: ngày có số bước < 85% số bước trung bình. Đặc biệt chú ý **hai ngày ngắn liền nhau**.
2. **Ngưỡng tắc** `busyThreshold / jammedThreshold`: ngưỡng ≤ 2 nghĩa là đi qua 1–2 lần đã đông hoặc tắc, nên tắc đường chi phối bài toán.
3. **Cận dưới phủ spot**: chia spot thành (số xe tuần tra) đường đi sao cho đường dài nhất ngắn nhất, tính với đường thông thoáng. Lệnh: `python3 tools/minmax_paths.py problems/qN.json 4 smooth`.

| | Q1 | Q2 | Q3 | Q4 | Q5 |
|---|---|---|---|---|---|
| Ngày ngắn | 2, **7–8** | 6, 8 | 6 | **5–6** | không có |
| Ngưỡng tắc | **1/2** | 4/5 | 4/6 | **2/4** | 3/7 |
| Cận dưới / ngày ngắn nhất | 55 / 64 | 54 / 74 | 55 / 68 | 59 / 70 | 48 / 66 |
| Loại | **khó** | dễ | dễ (sát) | **khó** | dễ |

Quy tắc: đề là **khó** nếu ngưỡng tắc ≤ 2, **hoặc** có hai ngày ngắn liền nhau, **hoặc** cận dưới > 80% ngày ngắn nhất. Còn lại là **dễ**.

### 11.2 Chọn xe (chung cho cả hai loại, ~15 s)
```bash
./solver/hexudon kinds problems/qN.txt --day-ms 300 --threads 8 --maxref 2 --reps 3
```
Lấy dòng hạng 1 (xếp theo **trung bình** D rồi Q). Kết quả luôn là 1 xe tiếp tế.

### 11.3 Đề KHÓ — tối đa D (Q1, Q4)
Mục tiêu: không mất loại ở ngày ngắn. Toàn bộ chi phí là để giữ D; Q là thứ yếu.

**Bước 1 — khung cho cặp ngày ngắn liền nhau** (tính trước; khi thi chạy trên laptop thứ 2 trong lúc các ngày đầu diễn ra):
```bash
# đối số: đề, số xe tuần tra, ngày a, ngày b (đánh số từ 0), số giây, nối tiếp (1), file ra
THREADS=8 ./tools/pair_study problems/q1.txt 4 6 7 300 1 out/q1_pair78.txt     # Q1: ngày 7–8
THREADS=8 ./tools/pair_study problems/q4.txt 4 4 5 300 1 out/all/q4_pair56.txt # Q4: ngày 5–6
```
Kết quả phải ghi "KHẢ THI": Q1 được 60/65 và 62/64 bước, Q4 được 56/70 và 57/73.
Biến `FUELCAP=100 EXEMPT1=1` thêm ràng buộc xăng; với Q1 không giúp tăng điểm nên không dùng.

**Bước 2 — chạy trận** (25 s/ngày, chốt từng ngày):
```bash
./solver/hexudon solve problems/q1.txt out/q1_run.txt --kinds 0,0,1,0,0 --threads 8 --contest 1 --seed 6 \
   --rbeam 3 --rcands 4 --rdepth 2 --rkeep 2 --reserve 1 --pair out/q1_pair78.txt
```
| Tham số | Ý nghĩa | Vì sao cần cho đề khó |
|---|---|---|
| `--contest 1` | ngân sách = daySeconds − 5 s (25 s) | đúng luật thi |
| `--rbeam 3 --rcands 4 --rdepth 2 --rkeep 2` | beam cuốn chiếu: 4 ứng viên cho hôm nay, mở rộng 2 ngày bằng mô phỏng chính xác, giữ 3 nhánh | chọn kế hoạch hôm nay theo hệ quả 2 ngày sau (vị trí, xăng, tắc đường) |
| `--rdepth-short 3` (mặc định) | trước ngày ngắn nhìn trước 3 ngày | nhìn qua được cả cặp ngày ngắn |
| `--horizon 2` (mặc định) | SA tối ưu hôm nay + ngày mai | giữ D ở ngày mai |
| `--pred-traffic 1` (mặc định) | dự báo tắc đường cho ngày nhìn trước | +3,5 D trên Q1 |
| `--reserve 1` | đặt trước đường cho ngày ngắn: cấm mềm 2 ngày trước | ngày ngắn có đường thông thoáng |
| `--pair file` | khung cặp ngày ngắn: cấm đường ngày 5–7, gieo lộ trình cố định ngày 7–8 | phủ đủ cả hai ngày ngắn |
| `--ban-pen 6 --ban-pen-far 3` (mặc định) | phạt mạnh nếu ngày ngắn là ngày mai, nhẹ nếu là ngày kia | không làm ngày 5 mất loại |
| `--fuel-before 0.05` (mặc định) | thưởng xăng cuối ngày trước ngày ngắn | ít phải vòng đi tiếp xăng |

**Bước 3 — nhiều seed, giữ bản tốt nhất** (D dao động ±2 theo seed):
```bash
for sd in 5 6 7; do ./solver/hexudon solve ... --seed $sd ...; done
./solver/hexudon check problems/q1.txt out/q1_run.txt
```
Kết quả: **Q1 317/395** (seed 6; các seed khác 314–317), **Q4 320/409**.

### 11.4 Đề DỄ — tối đa Q (Q2, Q3, Q5)
Mục tiêu: D = 320 gần như chắc chắn, nên dồn sức vào số phần udon. Những gì phục vụ D (cấm đường, nhìn trước sâu trong SA) làm Q giảm.

**Chạy trận** (25 s/ngày):
```bash
./solver/hexudon solve problems/q2.txt out/q2_run.txt --kinds 0,0,0,1,0 --threads 8 --contest 1 --seed 6 \
   --rbeam 3 --rcands 4 --rdepth 2 --rkeep 2 --horizon 1
```
Khác với đề khó:
- **`--horizon 1`**: SA chỉ tối ưu hôm nay, nên toàn bộ vòng lặp dồn cho Q. **Beam vẫn giữ `--rdepth 2`**: các ứng viên hôm nay vẫn được mô phỏng chính xác thêm 2 ngày, nên phương án nào làm mất loại ngày mai sẽ bị loại. Đây là cách giữ D mà không tốn sức tìm kiếm.
- **Không dùng `--reserve` / `--pair`**: ngưỡng tắc cao, cấm đường chỉ làm lộ trình dài thêm.

Thí nghiệm (8 seed, 2 s/ngày, chỉ SA, không beam) cho thấy:
| Cấu hình | Q2: D / Q trung bình | Q5: D / Q trung bình |
|---|---|---|
| mặc định (horizon 2) | 320,0 / 488,2 | 320,0 / 419,5 |
| `--horizon 1` (không beam) | 319,9 / **503,9** | **317,8** / 423,5 |
| `--pred-traffic 0` | 319,8 / 490,5 | 319,9 / 419,9 |
| `--w-spotend 1.5` | 320,0 / 486,6 | 319,4 / 417,4 |

→ `--horizon 1` một mình làm Q5 mất D. **Phải kết hợp với beam cuốn chiếu** (`--rbeam 3 --rdepth 2`) để beam giữ D.

**Nhiều seed** (Q dao động ±6 theo seed): Q5 các seed cho 443 / 451 / 452 / **455**.

Kết quả đúng luật:
| Đề | Cấu hình | D / Q | Đầu bảng trước đó |
|---|---|---|---|
| Q2 | dễ (`--horizon 1` + beam) | 320 / **527** | 320 / 524 |
| Q3 | khó (`--reserve 1`, horizon 2) | 320 / **488** | 320 / 486 |
| Q5 | dễ, seed 5 | 320 / 455 | 320 / 455 |
Q3 nằm sát ranh giới (cận dưới 55/68 = 81%) và đã đạt hạng 1 với cấu hình khó. Muốn thử thêm Q thì chạy cấu hình dễ với vài seed.

### 11.5 Tóm tắt một dòng
- **Khó:** `--contest 1 --rbeam 3 --rcands 4 --rdepth 2 --rkeep 2 --reserve 1 --pair <khung cặp ngày ngắn>`
- **Dễ:** `--contest 1 --rbeam 3 --rcands 4 --rdepth 2 --rkeep 2 --horizon 1`
- **Cả hai:** chọn xe bằng `kinds` (trung bình nhiều seed), dùng `--threads 8`, chạy 3–4 seed, kiểm tra bằng `check` rồi mới nộp.

## 12. Chiến thuật 2 máy: máy B tìm khung cặp ngày ngắn, máy A chạy cả trận

Luật cho mỗi đội mang 2 laptop, nối với nhau qua LAN (switch hoặc hub tự chuẩn bị). Việc nặng nhất của đề khó là **tối ưu chung cặp ngày ngắn**: `pair_study` cần 150–300 s chạy hết nhân. Nếu chạy trên máy A thì máy A mất thời gian lập kế hoạch các ngày đầu. Vì vậy tách hai việc cho hai máy:

| | Máy A ("máy thi") | Máy B ("máy phụ") |
|---|---|---|
| Nhiệm vụ | chọn xe, lập và nộp kế hoạch từng ngày (25 s/ngày) | tính khung cặp ngày ngắn, gửi file sang A |
| Lệnh | `solver/hexudon solve ... --reserve 1 --pair-wait out/pair.txt` | `tools/machineB_pair.sh <đề> <a> <b> <giây> <đích>` |
| Dùng nhân | 8 luồng | toàn bộ nhân |

### 12.1 Mốc thời gian (đề có `daySeconds` = 30 s, cửa sổ chọn xe 30 s)
```
t = −15 s   bản đồ hiện ra (trước cửa sổ chọn xe)  → A và B cùng tải đề (GET /game/config)
t =   0     cửa sổ chọn xe mở (30 s)              → A: kinds (~15 s) rồi nộp loại xe
                                                     B: BẮT ĐẦU pair_study (dùng hết nhân)
t =  30     ngày 1 ... mỗi ngày 30 s               → A: lập + nộp từng ngày
t =  30·k   đầu ngày (a−2)                         → HẠN CHÓT để B gửi khung (cấm đường 2 ngày trước ngày a)
```
Thời gian máy B có được = 15 s + 30 s + 30 s × (a − 3) ngày:
| Đề | Cặp ngày ngắn | Khung cần có trước | Thời gian máy B có |
|---|---|---|---|
| Q1 | 7–8 | đầu ngày 5 | ≈ 15 + 30 + 4×30 = **165 s** |
| Q4 | 5–6 | đầu ngày 3 | ≈ 15 + 30 + 2×30 = **105 s** |

Đặt số giây cho máy B nhỏ hơn mức này một chút (Q1: 150 s, Q4: 90 s) để kịp chép file.

### 12.2 Máy A — chạy cả trận, tự nạp khung khi file tới
```bash
./solver/hexudon solve problems/q1.txt out/q1_live.txt --kinds 0,0,1,0,0 --threads 8 --contest 1 \
   --rbeam 3 --rcands 4 --rdepth 2 --rkeep 2 --reserve 1 --pair-wait out/pair.txt
```
- **Trước khi có khung:** `--reserve 1` tự đặt trước đường cho mọi ngày ngắn theo cách tuần tự (tính nhanh, chưa tối ưu chung). Trận vẫn chạy bình thường; nếu máy B hỏng thì đây là phương án dự phòng.
- **Đầu mỗi ngày,** solver kiểm tra `out/pair.txt`. Có file thì nạp ngay: gieo lộ trình cố định cho ngày a, b và tính lại lệnh cấm đường từ ngày hiện tại trở đi. Log in ra `[2-máy] nạp khung cặp ngày ở đầu ngày X`.
- `--pair-from-day k` (chỉ dùng khi mô phỏng): coi như file chỉ có từ đầu ngày k, để thử trường hợp khung tới trễ.

### 12.3 Máy B — tính khung rồi gửi
```bash
# Q1: cặp ngày 7–8, có ~150 s; gửi qua LAN sang máy A
bash tools/machineB_pair.sh problems/q1.txt 7 8 150 user@<ip-máy-A>:procon_hexudon/out/pair.txt
# Q4: cặp ngày 5–6, có ~90 s
bash tools/machineB_pair.sh problems/q4.txt 5 6 90 user@<ip-máy-A>:procon_hexudon/out/pair.txt
```
- Script ghi ra file tạm rồi mới đổi tên (`.tmp` → tên thật), nên máy A không bao giờ đọc phải file dở.
- Kiểm tra dòng kết quả: phải là "KHẢ THI" (ví dụ ngày 7 cần 60/65, ngày 8 cần 62/64). Nếu "KHÔNG khả thi" thì **đừng gửi**; máy A sẽ tự dùng đặt trước đường tuần tự.
- Gửi xong, máy B rảnh. Có thể chạy song song một bản sao của máy A làm dự phòng nóng, nhận cùng trạng thái từ server, để thay thế nếu máy A treo.
- Chuẩn bị trước giờ thi: bật SSH trên máy A (macOS: System Settings → General → Sharing → Remote Login), thêm khoá SSH của máy B, thử `scp` một file nhỏ.

### 12.4 Hạn chế hiện tại (cần làm thêm trước khi thi thật)
- Chế độ `solve` **tự mô phỏng cả trận ngay trên máy**. Ở practice (1 đội) cách này đúng tuyệt đối: đã kiểm chứng server khớp 10/10 ngày ở cả 5 đề. Nhưng trận thật có nhiều đội, và tình trạng đường phụ thuộc xe của các đội khác.
- Vì vậy khi thi thật, máy A cần một **client theo ngày**: mỗi ngày đọc trạng thái từ server (vị trí, xăng, tình trạng đường), lập kế hoạch đúng ngày đó, rồi nộp. Phần lõi (`expandState`, đặt trước đường, `--pair-wait`) dùng lại được nguyên vẹn; chỉ cần thay bước "mô phỏng sang ngày sau" bằng "đọc trạng thái server". Phần này **chưa được cài**.
- Với nhiều đội, phân tích "cặp ngày ngắn" chỉ là gần đúng: đội khác cũng có thể đi qua các ô đường mình đã giữ chỗ.

### 12.5 Kết quả mô phỏng (Q1, máy B có 150 s)
(đang chạy — bổ sung khi có kết quả)
