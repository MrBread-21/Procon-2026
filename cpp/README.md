# Solver C++ HEXUDON

Lõi thuật toán là solver của đội 62 (xem `THUAT_TOAN.md` ở thư mục gốc): simulator chính xác, tìm đường Dijkstra hai tiêu chí, SA từng ngày, beam qua các ngày và đặt trước đường cho ngày ngắn. Phần bổ sung gồm các chế độ chạy theo từng ngày cho trận nhiều đội, luật tự chọn chế độ khó/dễ, chạy hai máy và chuỗi kế hoạch qua các ngày.

## Build

```bash
bash cpp/build.sh                    # hexudon.exe, hexudon_big.exe, pair_study.exe, tối ưu cho CPU máy đang build
ARCH=x86-64-v3 bash cpp/build.sh     # bản chạy được trên máy khác có AVX2
```

Trên Windows bắt buộc build `-static`. Nếu không, chương trình nạp `libstdc++` của Git và hỏng heap ngẫu nhiên.

Trên Windows cũng bắt buộc có `-Wa,-muse-unaligned-vector-move` (đã có trong build.sh). Windows chỉ căn stack 16 byte, còn GCC build với AVX lại ghi lệnh `vmovdqa` 32 byte lên stack, nên chương trình crash ngẫu nhiên (lỗi đã biết của GCC, bug 54412). Sau khi build, `objdump -d hexudon.exe | grep -c vmovdqa` phải bằng 0.

`hexudon.exe` xử lý tối đa 64 spot và 64 loại. Bản đồ lớn hơn dùng `hexudon_big.exe`, tối đa 256. Bản thường gặp bản đồ lớn sẽ thoát với mã 5.

## Đề

Đề ở dạng text: `python cpp/prep.py config.json > problem.txt`, hoặc dùng `cpp_bridge.problem_text`.

## Các chế độ

| Chế độ | Lệnh | Dùng khi |
|---|---|---|
| `pick` | `pick problem.txt --budget-ms 20000 --threads T` | Chọn xe trong cửa sổ chọn xe. Dòng cuối là `best 0,0,1,0,0`. |
| `pairs` | `pairs problem.txt --kinds K` | Liệt kê cặp ngày ngắn liền nhau: `pair a b deadline P` (chỉ số từ 0) hoặc `none`. |
| `prep` | `prep problem.txt --kinds K --cache C --auto 2` | Dựng cache phân vùng ngay sau khi chọn xe, in chế độ khó/dễ. |
| `day` | `day problem.txt state.txt out.txt --budget-ms N --threads T --cache C --warm W --pair-wait P <cờ>` | Lập kế hoạch cho đúng ngày hiện tại từ trạng thái máy chủ. |
| `solve` | `solve problem.txt plan.txt --kinds K --contest 1 --rbeam 3 ...` | Mô phỏng cả trận một đội offline. Practice là tất định. |
| `check` | `check problem.txt plan.txt` | Chấm lại plan bằng simulator chính xác. |

Cờ dùng khi thi nằm trong `DEFAULT_FLAGS` của `src/hexudon/cpp_bridge.py`:

```
--auto 2 --rbeam 3 --rcands 4 --rdepth 2 --rkeep 2 --multi-easy 5 --hard-busy-max 3 --chain 1 --reserve-frac 0.92
```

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

Kế hoạch được mô phỏng lại trước khi ghi. Chương trình ghi ra file `.tmp` rồi đổi tên. Khi lỗi, chương trình thoát với mã khác 0 và không ghi file. Solver cũng ghi sớm một bài hợp lệ ngay khi có, để client vẫn có bài nếu solver hết giờ.

### Khi có nhiều đội

Trạng thái đường hôm nay lấy đúng giá trị máy chủ trả về. Với các ngày nhìn trước, lượt đứng của đội khác được ước lượng từ trạng thái đường trừ phần của đội mình:

- ô thông: lấy cận dưới;
- ô đông: lấy giữa khoảng;
- ô tắc: lấy cận dưới.

### Chế độ khó và dễ

Cấu hình khó gồm đặt trước đường cho ngày ngắn (`--reserve 1`) và `--horizon 2`. Cấu hình này giữ được D trên đề có ngày ngắn và ngưỡng đông thấp, nhưng làm giảm Q. Cấu hình dễ là `--horizon 1`, không đặt trước đường.

- `--auto 1`: luôn dùng cấu hình khó.
- `--auto 2`: chỉ dùng cấu hình khó khi D bị đe doạ, tức là số bước cần để phủ mọi loại (chia cho số xe tuần tra) lớn hơn `--cover-frac` (0,75) lần số bước của ngày ít bước nhất, hoặc busy × players ≤ `--hard-busy` (2). Quyết định được lưu trong `<cache>.mode` để các lần gọi sau không tính lại.
- `--multi-easy N`: trận có từ N đội trở lên thì đề khó vẫn chơi dễ. Khi nhiều đội, lượt đi của mình chỉ chiếm khoảng 1/N lưu lượng, nên đặt trước đường không giữ được D mà vẫn làm giảm Q.
- `--hard-busy-max K`: đề khó mà busy × players > K thì chơi dễ, vì khi ngưỡng đông cao thì rất ít ô thật sự bị đông.
- `--reserve-frac F`: ở cấu hình khó, ngày có ít hơn F lần số bước trung bình được coi là ngày ngắn (đặt trước đường, hai ngày trước tránh đường đó, nhìn trước 3 ngày). Mặc định dùng `--short-frac` (0,85). Cấu hình thi đặt 0,92: Practice Q1 có ngày 5 dài 79 bước (0,90 lần trung bình) trước đây không được giữ đường nên mất loại ở khoảng nửa số lượt; với 0,92 ngày 5 đủ 32 loại ở 10/10 lượt thử, D trung bình 314,5 lên 315,0, Q giảm khoảng 10. Cấu hình dễ không dùng cờ này.

Với `--multi-easy` và `--hard-busy-max`, `prep` vẫn báo "hard" nên client vẫn cho solver đủ thời gian của ngày.

### Chuỗi kế hoạch (`--chain 1`)

Mỗi ngày solver lưu kế hoạch các ngày sau của nút beam tốt nhất vào file warm. Với `--chain 1`, file warm giữ cả chuỗi ngày d+1 tới d+L thay vì chỉ ngày d+1. Hôm sau, nếu trạng thái khớp dự đoán, kế hoạch nguyên văn của chuỗi được thêm làm ứng viên ở mỗi tầng beam, và beam luôn giữ một nút thuộc chuỗi. Nhờ vậy số loại mà hôm trước đã tìm thấy không bị mất chỉ vì lần tìm hôm nay không gặp lại. Solver mặc định tắt cờ này; cấu hình thi bật nó qua `DEFAULT_FLAGS`.

`--warm-alt p1,p2,...` cho solver thử thêm các file warm khác khi file `--warm` không khớp trạng thái. Khi chạy hai máy, bài được nộp hôm trước có thể là của máy kia, nên mỗi máy thử thêm warm của máy kia.

### Khung cặp ngày ngắn bằng hai máy

Máy B chạy:

```
pair_study problem.txt P a b <giây> 1 <file>
```

Máy B cần chép file kết quả sang máy A trước đầu ngày `deadline`. Máy A truyền file đó qua `--pair-wait`. Cặp nào không còn đủ `--pair-min-seconds` giây trước hạn thì bỏ.

### Portfolio theo ngày bằng hai máy

Trận vẫn chạy một lượt. Mỗi ngày, cả hai máy lập bài cho cùng một trạng thái, và máy A nộp bài tốt hơn. Máy B không bao giờ nộp.

1. Máy A chạy client thi với `--algorithm cpp --peer-dir`. Đầu mỗi ngày, máy A ghi trạng thái thật vào `state_XX.txt` trong thư mục cpp của trận, qua file `.tmp` rồi đổi tên.
2. Máy B chạy `python -X utf8 -m hexudon.machine_b <game_id> --dest <thư mục cpp của máy A> --portfolio`. Máy B đọc `state_XX.txt`, lấy hạn ngày từ máy chủ và chạy `day` với nhiều seed song song (`--portfolio-runs`, mặc định `--threads // 5`, từ 1 tới 4) cho tới khi còn `--peer-margin` giây (mặc định 3). Sau đó máy B ghi bài tốt nhất vào `day_XX_seedB.txt`, với dòng đầu là `state <mã băm file trạng thái>`, kèm file warm của bài đó.
3. Khi C++ của máy A xong (còn 2 s trước hạn), máy A đọc bài của máy B nếu đã có. Máy A bỏ bài đó nếu mã băm không khớp hoặc mô phỏng không hợp lệ. Hai bài được xếp theo thứ tự sau:
   - U và D sau hôm nay;
   - nếu hoà và hai bên nhìn trước cùng số ngày: D rồi Q của dòng `look`;
   - cuối cùng là Q hôm nay.

Máy B dùng cache phân vùng do máy A dựng (`cache.bin`) và các khung cặp ngày đã gửi sang máy A. Khi `pair_study` đang chạy, portfolio chỉ dùng `--portfolio-threads` luồng (mặc định 1/3 `--threads`), còn lại dành cho khung.

Máy B ghi nhịp tim vào `machine_b.alive` mỗi giây. Nếu khoảng 6 s không thấy file này đổi, máy A tự chạy như một máy: tự tính khung cặp ngày còn lại và không chờ bài của máy B nữa.

Đo trên một máy: `run_day_bench.py --peer-seed 2 [--peer-threads T]` chạy máy B ngay sau máy A mỗi ngày, cùng ngân sách, nên mỗi ngày tốn gấp đôi thời gian. Cột `bài chọn` cho biết bài của máy nào được chọn mỗi ngày.
