# HEXUDON: solver và client thi Procon Việt Nam 2026

*English version below.*

Mã nguồn của team PKA_CR7isGOAT đến từ Đại học Phenikaa cho bài **HEXUDON** ở Procon Việt Nam 2026 (đề bài: [Đề bài/2026_Procon_Problem VI.pdf](<Đề%20bài/2026_Procon_Problem%20VI.pdf>)). Dự án này là lời giải của đội trong giải này.

- **Solver C++** lập lộ trình cho cả đội xe từng ngày. Lõi thuật toán là của đội 62 (Hạng 7 vòng chung kết) (xem [THUAT_TOAN.md](THUAT_TOAN.md)). Nhóm bổ sung các chế độ cho trận nhiều đội, giải trước ngày sau, chạy hai máy và build PGO.
- **Client Python** nối với máy chủ thi: chọn xe, lấy trạng thái từng ngày, gọi solver, nộp bài trước hạn, lưu checkpoint để chạy tiếp khi bị ngắt giữa trận.
- **Chạy hai máy:** máy B giải cùng ngày bằng seed khác và ghi bài vào thư mục chia sẻ, máy A chọn bài tốt hơn rồi nộp.
- **Planner và simulator Python** (bản trước khi có solver C++), dùng làm dự phòng và để kiểm tra bài.
- Công cụ thử nghiệm, mô phỏng trận nhiều đội, báo cáo và tài liệu.

## Ngày thi 10/12/2026: chuyện đã xảy ra

Đội không qua vòng 1, xuống vòng vớt cũng bị loại. Trên Practice và Mock hệ thống thường đứng nhóm đầu (xem phần kết quả bên dưới), nên nguyên nhân chính nằm ở vận hành hơn là thuật toán:

- **Lỗi "URL not found" giữa trận.** Tất nhiên URL thi đấu sẽ khác với URL luyện tập, nhưng tình huống này xảy ra khi đang thi đấu trận 3 vòng 1. Cơ chế của bài giải là chạy 1 lần demo để giữ điểm và chạy lại tối ưu nhất ở lần 2 để lấy điểm tốt nhất. Đội đã gặp "url not found" và đến 51 giây sau (đội có ghi lại log mạng nhưng không muốn đưa ra, mong độc giả thông cảm) mới phát hiện. Đội cũng ghi nhận sai lầm này vì đã không tính đến tình huống này trong việc chuẩn bị cho giải đấu, hệ quả dẫn tới đội bị mất kết quả tốt nhất của 1 ngày trong trận 3 và từ hạng 1 xuống hạng 3 của trận. Đội chưa gặp lỗi này lần nào khi luyện tập.
- **Chạy nhầm `--no-pipeline` ở map easy.** Cờ này tắt việc giải trước ngày sau, nên mỗi ngày bài cuối được nộp sát hạn. Thời gian phản hồi tăng, và nếu mạng trục trặc gần hạn thì ngày đó chỉ còn bài nhanh. Ở map easy các đội mạnh thường bằng nhau về số loại, nên thứ hạng phụ thuộc vào số suất và thời gian phản hồi. Haha lần đầu thi đấu của author nên trận đầu cũng có phần run, đáng tiếc là đội đã thi tệ ở 2/4 trận trong vòng 1.
- **Mất log.** Sau vòng vớt laptop tự khởi động lại, mất hết các dòng client in ra màn hình, nên không còn dòng lỗi gốc để tìm nguyên nhân lỗi URL.

### Lưu ý cho các đội thi sau

1. **Thử đúng máy chủ thi ngay từ buổi kiểm tra kỹ thuật.** Địa chỉ, chứng chỉ, mạng LAN và cách cấp ID trận có thể khác hẳn lúc luyện tập. Chạy trọn một trận trên đúng máy chủ đó, bằng đúng lệnh sẽ dùng khi thi.
2. **Client không được dừng vì một lỗi mạng hay lỗi HTTP** (404, hết thời gian chờ, mất DNS). Bắt lỗi, thử lại, và mỗi ngày luôn nộp sớm một bài an toàn.
3. **Chốt một lệnh thi duy nhất, in ra giấy, không đổi cờ trong lúc thi.** Các trận nối nhau chỉ cách vài chục giây, không có thời gian cân nhắc. Nếu mỗi kiểu map cần chế độ khác nhau thì để chương trình tự chọn theo cấu hình trận.
4. **Ghi log ra file**, không chỉ in ra màn hình. Máy có thể hỏng bất cứ lúc nào, và log là thứ duy nhất giúp tìm lỗi sau đó.
5. **Chốt code trước ngày thi ít nhất 1-2 ngày.** Đêm cuối chỉ tập dượt, không thêm tính năng.
6. **Tập dượt đúng thể thức:** chuỗi 4 trận nối nhau, đổi ID trận thật nhanh, đủ cả hai máy, trên mạng giống ngày thi.
7. **Đừng suy chiến thuật từ trận thử.** Trận thử hôm trước ghi 24 đội trong cấu hình, còn trận thật ghi đúng 4-6 đội. Máy chủ dùng con số này để tính tắc đường, nên hai bên chơi rất khác nhau.
8. **Hai máy chỉ có lợi khi đã tập kỹ.** IP do mạng LAN của BTC cấp có thể đổi giữa các buổi, mật khẩu thư mục chia sẻ lại lưu theo IP. Một máy phải tự thi được khi máy kia hỏng.
9. **Chăm laptop:** cắm sạc, bật chế độ hiệu năng cao, kê cho thoáng. Laptop có thể khởi động lại giữa buổi.

## Bài toán

- Bản đồ lưới lục giác (tới 32×32) gồm ô đường, ao và các điểm bán udon, mỗi điểm bán một loại.
- Mỗi đội có 4-7 xe. Đầu trận đội chọn vai trò cho từng xe: **tuần tra** (ghé điểm bán để lấy udon) hoặc **tiếp tế** (nạp xăng cho xe tuần tra).
- Trận kéo dài 6-10 ngày. Mỗi ngày mỗi xe có một số bước cố định. Chi phí đi phụ thuộc địa hình và độ đông của đường, mà độ đông lại do lượt xe của mọi đội trong các ngày trước, nên các ngày ràng buộc lẫn nhau.
- Xếp hạng theo thứ tự: **U** (số loại udon thu được cả trận), rồi **D** (tổng số loại thu được mỗi ngày), rồi **Q** (tổng số suất), cuối cùng là tổng thời gian phản hồi.

## Cách hệ thống chạy khi thi

- **Chọn xe:** mô phỏng nhanh cả trận cho các đội hình, xếp theo U, D, Q. Thời gian còn lại của cửa sổ chọn xe dùng để giải trước ngày 1.
- **Mỗi ngày:** client nộp ngay một bài nhanh bằng planner Python cho an toàn, đồng thời chạy solver C++ tới gần hạn, rồi nộp lại bài C++ nếu không mất loại so với bài nhanh.
- **Giải trước ngày sau** (mặc định bật ở đề dễ): khi đã chốt bài ngày d thì dự đoán được trạng thái đầu ngày d+1, nên client giải ngày d+1 ngay trong ngày d và nộp gần như tức thì khi ngày mới mở. Nếu xe đội khác làm trạng thái lệch dự đoán, client nắn bài theo đường thật, không được thì giải lại. Tắt bằng `--no-pipeline` (mỗi ngày giải đủ thời gian trên trạng thái thật).
- **Đề dễ hay khó:** solver tự xếp đề. Đề khó (ít đội, ngưỡng tắc thấp, ngày ngắn liền nhau) thì giữ đường cho ngày ngắn. Còn lại chơi kiểu dễ để lấy nhiều suất.
- **Hai máy:** máy B giải cùng ngày bằng seed khác và tính khung cho cặp ngày ngắn. Mất máy B thì máy A tự chạy một mình.

## Kết quả trước ngày thi

Practice (trận 28, 26 s mỗi ngày như khi thi, hai máy, trung bình 4-10 lượt mỗi câu):

| Câu  | Q1            | Q2        | Q3        | Q4           | Q5        |
| ----- | ------------- | --------- | --------- | ------------ | --------- |
| D / Q | 313-314 / 384 | 320 / 531 | 320 / 492 | 319,75 / 408 | 320 / 450 |

Mock 05/12, một máy, có giải trước ngày sau (Q và thời gian phản hồi mỗi trận):

| Câu           | Q01        | Q02        | Q03        | Q04        | Q05        | Q06        | Q11        | Q18       |
| -------------- | ---------- | ---------- | ---------- | ---------- | ---------- | ---------- | ---------- | --------- |
| Q / phản hồi | 739 / 12 s | 763 / 12 s | 875 / 15 s | 737 / 12 s | 955 / 19 s | 885 / 13 s | 326 / 10 s | 314 / 7 s |

Số đo chi tiết và các hướng đã thử nằm ở [docs/cpp_solver_nhat_ky.md](docs/cpp_solver_nhat_ky.md).

## Cài đặt

Cần:

- **Python 3.10+.** Client và planner chỉ dùng thư viện chuẩn. `pytest` để chạy test. Các thư viện trong `experiments/requirements-report.txt` chỉ cần khi xuất lại báo cáo.
- **g++ hỗ trợ C++17** và **bash**: Windows dùng MinGW-w64 (ví dụ winlibs) cùng Git Bash, Linux và macOS dùng g++ có sẵn.

Build solver (mỗi máy tự build vì solver tối ưu theo CPU của máy):

```bash
bash cpp/build.sh                    # hexudon.exe tối ưu cho CPU máy này, qua PGO
ARCH=x86-64-v3 bash cpp/build.sh     # bản chạy được trên mọi máy có AVX2
```

Tạo file `.env` ở thư mục gốc (file này nằm trong `.gitignore`, không commit):

```
HEXUDON_TOKEN=<token của đội>
HEXUDON_BASE_URL=<địa chỉ máy chủ thi, bỏ trống thì dùng máy chủ Practice/Mock>
HEXUDON_CA_FILE=<file chứng chỉ CA, chỉ cần khi máy chủ dùng chứng chỉ tự ký>
HEXUDON_GAME_ID=<ID trận, có thể bỏ trống và gõ ID trên lệnh>
HEXUDON_TEAM_ID=<mã đội>
```

## Chạy

Xem trước cấu hình một trận, không nộp gì:

```bash
python -X utf8 play_match.py <ID_TRAN> --inspect --algorithm cpp --mode timed
```

Một máy:

```bash
python -X utf8 play_match.py <ID_TRAN> --algorithm cpp --mode timed --cpp-threads 7 --single-machine
```

Hai máy (máy A chia sẻ thư mục `results/live` để máy B ghi vào):

```bash
# Máy A
python -X utf8 play_match.py <ID_TRAN> --algorithm cpp --mode timed --cpp-threads 7 --peer-dir
# Máy B (PowerShell)
$env:PYTHONPATH="src"; python -X utf8 -m hexudon.machine_b <ID_TRAN> --share "\\<IP máy A>\live" --portfolio --threads 16
```

- Bị ngắt giữa trận thì chạy lại đúng lệnh cũ, client đọc checkpoint và chơi tiếp.
- `--wait-open`: bật lệnh sẵn, client tự vào khi trận mở chọn xe (dùng khi thử trên Mock).
- `--no-pipeline`: tắt giải trước ngày sau.

Hướng dẫn đầy đủ (cắm mạng LAN, chia sẻ thư mục, cài máy B, danh sách kiểm tra) nằm trong [huong_dan_setup/](huong_dan_setup/README.md).

Chạy test chính:

```bash
python -m pytest -q tests/test_live_runner.py tests/test_exact.py tests/test_tour.py
```

## Cấu trúc thư mục

| Đường dẫn                                                 | Nội dung                                                                                                    |
| ------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------ |
| `play_match.py`                                             | chạy một trận (client thi)                                                                                |
| `cpp/`                                                      | solver C++ (`hexudon.cpp`), khung cặp ngày ngắn (`pair_study.cpp`), script build và PGO              |
| `src/hexudon/live.py`, `live_api.py`, `live_storage.py` | client thi, gọi API, lưu checkpoint                                                                        |
| `src/hexudon/cpp_bridge.py`                                 | gọi solver C++, cờ mặc định khi thi                                                                     |
| `src/hexudon/machine_b.py`                                  | máy B                                                                                                       |
| `src/hexudon/tour.py`, `simulator.py`, `model.py`, ...  | planner và simulator Python                                                                                 |
| `thi_dau.py`, `toi_uu_practice.py`, `phan_tich_map.py`  | công cụ cũ: thi mọi câu của một trận, tối ưu Practice, phân tích map                             |
| `experiments/`                                              | công cụ đo, mô phỏng trận nhiều đội, tập dượt, vòng lặp Practice và Mock, đề dùng để đo |
| `tests/`                                                    | test của planner, simulator và client                                                                      |
| `docs/`                                                     | tài liệu thiết kế, báo cáo, số đo                                                                    |
| `huong_dan_setup/`                                          | hướng dẫn cài đặt và chạy                                                                            |
| `Đề bài/`                                                | đề bài, ảnh giao diện và file mẫu của BTC                                                            |

## Tài liệu

| Tài liệu                                                      | Nội dung                                                      |
| --------------------------------------------------------------- | -------------------------------------------------------------- |
| [THUAT_TOAN.md](THUAT_TOAN.md)                                   | ý tưởng giải thuật của solver C++                        |
| [cpp/README.md](cpp/README.md)                                   | các chế độ của solver, định dạng file, cờ dòng lệnh |
| [docs/cpp_solver_nhat_ky.md](docs/cpp_solver_nhat_ky.md)         | nhật ký số đo, các hướng đã thử                      |
| [huong_dan_setup/README.md](huong_dan_setup/README.md)           | cài đặt Windows và Linux, chạy một máy và hai máy     |
| [huong_dan_setup/thi_hai_may.md](huong_dan_setup/thi_hai_may.md) | ngày thi: nối mạng, lệnh chạy, tập dượt                |
| [docs/planner_python_cu.md](docs/planner_python_cu.md)           | planner Python cũ và công cụ phân tích map               |
| [docs/bao_cao.md](docs/bao_cao.md)                               | báo cáo môn học                                            |
| [docs/rules.md](docs/rules.md)                                   | tóm tắt luật                                                |

## Ghi nguồn

- Lõi thuật toán của solver C++ là của đội 62. Nhóm giữ nguyên lõi và bổ sung phần chạy theo từng ngày, chế độ nhiều đội, hai máy, giải trước ngày sau và PGO.
- Đề bài, ảnh giao diện và file mẫu trong `Đề bài/` thuộc Ban tổ chức Procon Việt Nam 2026.

## Giấy phép

Mã nguồn phát hành theo [giấy phép MIT](LICENSE). Thư mục `Đề bài/` thuộc Ban tổ chức, không nằm trong giấy phép này.

---

## English

Source code of team PKA_CR7isGOAT from Phenikaa University for the **HEXUDON** problem of Procon Vietnam 2026 (problem statement: [Đề bài/2026_Procon_Problem VI.pdf](<Đề%20bài/2026_Procon_Problem%20VI.pdf>)). This is the team's solution for the contest. Most documentation is in Vietnamese.

### Components

- **C++ solver** that plans routes for the whole fleet day by day. The core algorithm comes from team 62 (7th in the final, see [THUAT_TOAN.md](THUAT_TOAN.md)). We added modes for multi-team matches, solving the next day ahead of time, a two-machine setup and a PGO build.
- **Python client** for the contest server: picks vehicle roles, fetches the daily state, calls the solver, submits before the deadline, and checkpoints so a match can resume after a crash.
- **Two-machine mode:** machine B solves the same day with other seeds and writes its plans to a shared folder; machine A submits the better plan.
- **Python planner and simulator** (the version before the C++ solver), used as a fallback and to validate plans.
- Experiment tools, multi-team match simulation, reports and documentation.

### Contest day, 10/12/2026: what happened

We did not get through round 1, and we were knocked out again in the repechage. On Practice and Mock the system usually ranked near the top (see the Vietnamese results section), so the main causes were operational rather than algorithmic:

- **"URL not found" during match 3 of round 1.** The contest URL is of course different from the practice one, but this error came up in the middle of match 3. Each day the client submits a quick plan first to secure a score, then resubmits its best plan. The client hit "URL not found" and we only noticed 51 seconds later (we kept a network log but prefer not to publish it). We own this mistake: we had not prepared for this case. As a result we lost the best plan of one day in match 3 and dropped from 1st to 3rd in that match. We had never seen this error in practice.
- **Running `--no-pipeline` on the easy map by mistake.** This flag turns off solving the next day ahead of time, so every day's final plan was submitted near the deadline. Response time went up, and a network problem close to the deadline would leave only the quick plan. On easy maps the strong teams usually tie on brands, so servings and response time decide the ranking. It was the author's first contest and the nerves showed in the first match; sadly the team did badly in 2 of the 4 matches of round 1.
- **Lost logs.** After the repechage the laptop restarted on its own and all of the client's console output was gone, so the original error message needed to trace the URL error was lost.

### Advice for future contestants

1. **Test against the real contest server at the technical check.** Address, certificate, LAN and how match IDs are given out can all differ from practice. Play a full match on that server with the exact command you will use.
2. **Never let the client stop on one network or HTTP error** (404, timeout, DNS failure). Catch it, retry, and always submit a safe plan early each day.
3. **Fix one contest command, print it, and do not change flags during the contest.** Matches run back to back with only seconds in between. If map types need different modes, let the program pick from the match config.
4. **Write logs to a file**, not just the console. Machines fail, and the log is the only way to find out why afterwards.
5. **Freeze the code at least 1-2 days before the contest.** Use the last night for rehearsal only.
6. **Rehearse the real format:** four matches back to back, fast match ID changes, both machines, on a network like the venue's.
7. **Do not plan from the trial match alone.** The trial match config said 24 teams, the real matches said 4-6. The server uses this number for congestion, so the two play very differently.
8. **Two machines only help if well rehearsed.** IPs from the venue LAN can change between sessions, and share passwords are saved per IP. Each machine must be able to play alone if the other fails.
9. **Look after the laptop:** keep it plugged in, use a high-performance power mode, keep it cool. It may restart mid-session.

### The problem in short

- A hexagonal grid map (up to 32×32) with roads, ponds and udon shops, each shop selling one brand.
- Each team has 4-7 vehicles. At the start a team assigns each vehicle a role: **patrol** (visits shops to collect udon) or **refuel** (refuels patrol vehicles).
- A match lasts 6-10 days, with a fixed step budget per vehicle per day. Movement cost depends on terrain and road congestion, which comes from all teams' traffic on previous days, so the days are coupled.
- Ranking order: **U** (distinct brands over the match), then **D** (sum of distinct brands per day), then **Q** (total servings), then total response time.

### Setup

- **Python 3.10+.** The client and planner use only the standard library; `pytest` runs the tests.
- **A C++17 g++ and bash:** MinGW-w64 (for example winlibs) with Git Bash on Windows, the system g++ on Linux and macOS.

```bash
bash cpp/build.sh                    # builds cpp/hexudon.exe for this CPU, with PGO
ARCH=x86-64-v3 bash cpp/build.sh     # portable build for any AVX2 machine
```

Create `.env` in the repository root (it is git-ignored):

```
HEXUDON_TOKEN=<team token>
HEXUDON_BASE_URL=<contest server URL; empty means the Practice/Mock server>
HEXUDON_CA_FILE=<CA certificate file, only for a server with a self-signed certificate>
HEXUDON_GAME_ID=<match ID, optional>
HEXUDON_TEAM_ID=<team ID>
```

### Running

```bash
# Inspect a match without submitting anything
python -X utf8 play_match.py <MATCH_ID> --inspect --algorithm cpp --mode timed
# One machine
python -X utf8 play_match.py <MATCH_ID> --algorithm cpp --mode timed --cpp-threads 7 --single-machine
# Two machines: machine A shares results/live, machine B writes into it
python -X utf8 play_match.py <MATCH_ID> --algorithm cpp --mode timed --cpp-threads 7 --peer-dir
python -X utf8 -m hexudon.machine_b <MATCH_ID> --share "\\<machine A IP>\live" --portfolio --threads 16   # with PYTHONPATH=src
```

If the client stops mid-match, run the same command again and it resumes from its checkpoint. `--no-pipeline` turns off solving the next day ahead of time. The full setup guide (LAN, folder sharing, machine B, checklist) is in [huong_dan_setup/](huong_dan_setup/README.md) (Vietnamese).

### Repository layout

| Path                            | Contents                                                                                    |
| ------------------------------- | ------------------------------------------------------------------------------------------- |
| `play_match.py`               | runs one match (contest client)                                                             |
| `cpp/`                        | C++ solver, short-day pair planner, build and PGO scripts                                   |
| `src/hexudon/`                | client, API wrapper, machine B, Python planner and simulator                                |
| `experiments/`                | benchmarks, multi-team simulation, rehearsal tools, Practice and Mock loops, benchmark maps |
| `tests/`                      | tests for the planner, simulator and client                                                 |
| `docs/`, `huong_dan_setup/` | design notes, reports, measurements, setup guides                                           |
| `Đề bài/`                  | problem statement, screenshots and sample files from the organizers                         |

### Credits

- The core algorithm of the C++ solver is by team 62. We kept the core and added the per-day contest modes, multi-team handling, the two-machine setup, next-day pre-solving and PGO.
- The problem statement, screenshots and sample files in `Đề bài/` belong to the Procon Vietnam 2026 organizers.

### License

The code is released under the [MIT License](LICENSE). The `Đề bài/` folder belongs to the organizers and is not covered by this license.
