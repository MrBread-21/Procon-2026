# HEXUDON: solver C++ và client thi

Nhánh `cpp-solver` dùng **solver C++** (lõi thuật toán của đội 62, xem [THUAT_TOAN.md](THUAT_TOAN.md)) trong client thi Python. Mỗi ngày client đọc trạng thái máy chủ, lập kế hoạch bằng C++ tới sát hạn rồi nộp. Có thể chạy một máy, hoặc hai máy (máy B tính phụ, máy A nộp bài).

Luật xếp hạng: **U** (số loại udon cả trận), rồi **D** (tổng số loại thu được mỗi ngày), rồi **Q** (tổng suất), cuối cùng là thời gian phản hồi.

## Hướng dẫn

| Muốn làm gì | Đọc |
|---|---|
| Thi bằng hai máy (build, cắm dây, lệnh chạy, tập dượt Practice) | [huong_dan_setup/thi_hai_may.md](huong_dan_setup/thi_hai_may.md) |
| Cài máy B chạy Windows | [huong_dan_setup/may_B_windows.md](huong_dan_setup/may_B_windows.md) |
| Cài đặt (Windows, Linux) và lệnh chạy một máy, hai máy | [huong_dan_setup/README.md](huong_dan_setup/README.md) |
| Planner Python cũ, công cụ phân tích map | [docs/planner_python_cu.md](docs/planner_python_cu.md) |
| Các chế độ của solver C++, định dạng file, cờ | [cpp/README.md](cpp/README.md) |
| Số đo chi tiết, bộ đo, các hướng đã thử | [docs/cpp_solver_nhat_ky.md](docs/cpp_solver_nhat_ky.md) |

Chạy nhanh một máy:

```bash
bash cpp/build.sh                                   # build solver (mỗi máy tự build)
python -X utf8 play_match.py ID_TRAN --algorithm cpp --cpp-threads 7 --single-machine
```

Token đặt trong `.env` (một dòng `HEXUDON_TOKEN=<token>`), không commit.

## Kết quả (29/11/2026)

Practice trận 28, giờ như khi thi (26 s/ngày), hai máy, trung bình 4-10 lượt mỗi câu với cấu hình thi hiện tại:

| Câu | Q1 | Q2 | Q3 | Q4 | Q5 |
|---|---|---|---|---|---|
| D / Q | 313-314 / 384 | 320 / 531 | 320 / 492 | 319,75 / 408 | 320 / 450 |

Theo điểm cao nhất từng đạt, đội đứng hạng 1 cả 5 câu trên bảng Practice. Mock 8 câu: 5590 so với 5600 của đội mạnh nhất (DAU 2).

## Cách hệ thống chạy khi thi

- **Chọn xe** (cửa sổ 30 s): `hexudon pick` mô phỏng nhanh cả trận cho các đội hình rồi xếp theo U, D, Q. Phần thời gian còn lại dùng để chạy trước solver ngày 1.
- **Giải trước ngày sau** (đề dễ, mặc định bật): trận nhiều đội thì đường gần như luôn thông, nên khi đã chốt bài ngày d thì biết trước trạng thái đầu ngày d+1. Client dùng thời gian của ngày d để giải ngày d+1 (cả máy B), ngày d+1 mở là nộp ngay nếu trạng thái máy chủ khớp dự đoán. Q như cũ, thời gian phản hồi khoảng 1 s mỗi ngày thay vì gần cả ngày. Lệch trạng thái thì ngày đó chạy như cũ. Tắt bằng `--no-pipeline`.
- **Mỗi ngày (khi không giải trước được):** client nộp ngay một bài nhanh bằng planner Python cho an toàn, đồng thời chạy `hexudon day` tới còn 2 s trước hạn, rồi nộp lại bài C++ nếu không mất loại so với bài nhanh.
- **Dễ hay khó:** solver tự xếp đề. Đề khó (ngày ngắn liền nhau, ngưỡng tắc thấp, ít đội) thì đặt trước đường cho ngày ngắn; còn lại chơi kiểu dễ để lấy nhiều suất.
- **Hai máy:** máy B tính khung cho cặp ngày ngắn và giải cùng ngày bằng seed khác; máy A chọn bài tốt hơn. Mất máy B thì máy A tự chạy một mình.

## Cấu trúc

| Đường dẫn | Nội dung |
|---|---|
| `cpp/hexudon.cpp`, `cpp/pair_study.cpp`, `cpp/build.sh` | solver C++, khung cặp ngày ngắn, script build |
| `src/hexudon/live.py` | client thi (`play_match.py`) |
| `src/hexudon/cpp_bridge.py` | gọi solver C++, cờ mặc định khi thi (`DEFAULT_FLAGS`) |
| `src/hexudon/machine_b.py` | máy B |
| `src/hexudon/{tour,simulator,model,...}.py` | planner và simulator Python (dự phòng, kiểm tra bài) |
| `experiments/` | công cụ đo, mô phỏng trận nhiều đội, tập dượt |
| `huong_dan_setup/` | hướng dẫn cài đặt và chạy |
