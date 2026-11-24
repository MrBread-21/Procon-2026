# Solver C++ HEXUDON

Solver gốc của đội 62 (xem `THUAT_TOAN.md` ở thư mục gốc), thêm chế độ lập kế hoạch theo ngày cho trận nhiều đội.

## Build

```bash
bash cpp/build.sh                    # hexudon.exe, hexudon_big.exe, pair_study.exe, tối ưu cho CPU máy đang build
ARCH=x86-64-v3 bash cpp/build.sh     # bản chạy được trên máy khác có AVX2
```

Trên Windows bắt buộc build `-static`. Nếu không, chương trình nạp `libstdc++` của Git và hỏng heap ngẫu nhiên.

Trên Windows cũng bắt buộc có `-Wa,-muse-unaligned-vector-move` (đã có trong build.sh). Windows chỉ căn stack 16 byte, còn GCC build với AVX lại ghi lệnh `vmovdqa` 32 byte lên stack, nên chương trình crash ngẫu nhiên (lỗi đã biết của GCC, bug 54412).

`hexudon.exe` xử lý tối đa 64 spot và 64 loại. Bản đồ lớn hơn dùng `hexudon_big.exe`, tối đa 256. Bản thường gặp bản đồ lớn sẽ thoát với mã 5.

## Đề

Đề ở dạng text: `python cpp/prep.py config.json > problem.txt`, hoặc dùng `cpp_bridge.problem_text`.

## Các chế độ

| Chế độ | Lệnh | Dùng khi |
|---|---|---|
| `pick` | `pick problem.txt --budget-ms 20000 --threads T` | Chọn xe trong cửa sổ chọn xe. Dòng cuối là `best 0,0,1,0,0`. |
| `pairs` | `pairs problem.txt --kinds K` | Liệt kê cặp ngày ngắn liền nhau: `pair a b deadline P` (chỉ số từ 0) hoặc `none`. |
| `prep` | `prep problem.txt --kinds K --cache C --auto 1` | Dựng cache phân vùng ngay sau khi chọn xe. |
| `day` | `day problem.txt state.txt out.txt --budget-ms N --threads T --auto 1 --cache C --warm W --pair-wait P --rbeam 3 --rcands 4 --rdepth 2 --rkeep 2` | Lập kế hoạch cho đúng ngày hiện tại từ trạng thái máy chủ. |
| `solve` | `solve problem.txt plan.txt --kinds K --contest 1 --rbeam 3 ...` | Mô phỏng cả trận một đội offline. Practice là tất định. |
| `check` | `check problem.txt plan.txt` | Chấm lại plan bằng simulator chính xác. |

### File trạng thái của `day`

```
day <d>                 # chỉ số từ 0
kinds <k0> <k1> ...
agent <pos> <fuel>      # mỗi xe một dòng, theo thứ tự xe
brands <b...>           # id loại gốc đã phục vụ trong trận
traffic <n>             # n dòng "<pos> <status>" cho hôm nay
stay1 <n>               # n dòng "<pos> <count>": lượt đứng trên ô đường của đội mình ngày d-1
stay2 <n>               # như trên cho ngày d-2
```

### File ra của `day`

File ra gồm:

- dòng `kinds ...`;
- dòng `score <loại hôm nay> <phần hôm nay>`;
- dòng `look L D Q`: L là số ngày sau hôm nay mà beam đã lập; D và Q là tổng từ hôm nay tới ngày đó của nhánh đã chọn (L = 0 thì chỉ hôm nay);
- mỗi xe một dòng lệnh;
- dòng `stay p:c ...`, là số lượt đứng trên ô đường của đội mình hôm nay.

Kế hoạch được mô phỏng lại trước khi ghi. Chương trình ghi ra file `.tmp` rồi đổi tên. Khi lỗi, chương trình thoát với mã khác 0 và không ghi file.

### Khi có nhiều đội

Trạng thái đường hôm nay lấy đúng giá trị máy chủ trả về. Với các ngày nhìn trước, lượt đứng của đội khác được ước lượng từ trạng thái đường trừ phần của đội mình:

- ô thông: lấy cận dưới;
- ô đông: lấy giữa khoảng;
- ô tắc: lấy cận dưới.

### Chế độ khó và dễ (`--auto 1`)

Cấu hình khó gồm đặt trước đường (`--reserve 1`) và `--horizon 2`. Cấu hình dễ là `--horizon 1`, không đặt trước đường. `--auto 1` luôn dùng cấu hình khó, dù có nạp được khung cặp ngày ngắn (`--pair`, `--pair-wait`) hay không.

Kết quả đo dưới đây là D, 1 lượt `day` 25 s/ngày, 7 luồng, không có khung (trừ dòng Q4 có khung):

| Map | Số seed | Cấu hình khó | Cấu hình dễ | Q khó − dễ |
|---|---|---|---|---|
| m28_q1 | 4 | 313,25 | 312,0 | −23 |
| gen_p28_0 | 4 | 320,0 | 319,25 | −19,5 |
| gen_p28_1 | 4 | 314,25 | 313,25 | −6,25 |
| m28_q4 | 4 | 318,75 | 318,0 | −11 |
| gen_lowfuel_1 | 2 | 256,5 | 253,0 | −2 |
| gen_old_0 | 2 | 200,0 | 199,5 | −18,5 |
| edge_na8_d7_s45 | 2 | 224,0 | 224,0 | −25,5 |
| gen_small_0 | 2 | 70,0 | 70,0 | +3,5 |
| Q4, có khung | 1 | 320 | 317–318 | |

Cấu hình khó không thua D ở map nào và U giữ tối đa ở mọi lượt. Q thấp hơn, nhưng xếp hạng theo U, rồi D, rồi Q.

`--w-road` (phạt mỗi bước trên đường ở ngày đứng ngay trước ngày ngắn) giữ mặc định 0. Đo cùng chuẩn trên cấu hình khó:

- seed 1 trên m28_q1 và gen_p28_1 với w = 1, 4, 16: mọi chênh lệch nằm trong nhiễu một lượt (±2–3 D), không có xu hướng theo w;
- w = 1 trên 4 map p28 × 4 seed: tổng D 5069 so với 5065 khi w = 0 (5 hơn, 3 thua, 8 hoà), nhưng Q giảm 2,5–42 mỗi map.

### Khung cặp ngày ngắn bằng hai máy

Máy B chạy:

```
pair_study problem.txt P a b <giây> 1 <file>
```

Máy B cần chép file kết quả sang máy A trước đầu ngày `deadline`. Máy A truyền file đó qua `--pair-wait`.

### Portfolio theo ngày bằng hai máy

Trận vẫn chạy một lượt. Mỗi ngày, cả hai máy lập bài cho cùng một trạng thái, và máy A nộp bài tốt hơn. Máy B không bao giờ nộp.

1. Máy A chạy client thi với `--algorithm cpp --peer-dir <thư mục cpp của trận>`. Đầu mỗi ngày, máy A ghi trạng thái thật vào `state_XX.txt` trong thư mục đó, qua file `.tmp` rồi đổi tên.
2. Máy B chạy `python -X utf8 -m hexudon.machine_b <game_id> --dest <thư mục cpp của máy A> --portfolio`. Máy B đọc `state_XX.txt`, lấy hạn ngày từ máy chủ và chạy `day` với seed 2 cho tới khi còn `--peer-margin` giây (mặc định 4). Sau đó máy B ghi `day_XX_seedB.txt`, với dòng đầu là `state <mã băm file trạng thái>`.
3. Khi C++ của máy A xong (còn 3 s trước hạn), máy A đọc bài của máy B nếu đã có. Máy A bỏ bài đó nếu mã băm không khớp hoặc mô phỏng không hợp lệ. Hai bài được xếp theo thứ tự sau:
   - U và D sau hôm nay;
   - nếu hoà và hai bên nhìn trước cùng số ngày: D rồi Q của dòng `look`;
   - cuối cùng là Q hôm nay.

Máy B dùng cache phân vùng do máy A dựng (`cache.bin`) và các khung cặp ngày đã gửi sang máy A. Khi `pair_study` đang chạy, portfolio chỉ dùng `--portfolio-threads` luồng (mặc định 1/3 `--threads`), còn lại dành cho khung.

Đo trên một máy: `run_day_bench.py --peer-seed 2 [--peer-threads T]` chạy máy B ngay sau máy A mỗi ngày, cùng ngân sách, nên mỗi ngày tốn gấp đôi thời gian. Cột `bài chọn` cho biết bài của máy nào được chọn mỗi ngày.
