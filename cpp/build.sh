#!/bin/bash
# Build solver C++ (Windows MinGW/winlibs hoặc Linux/macOS).
#   bash cpp/build.sh                  tối ưu cho CPU của máy đang build (-march=native), hexudon.exe qua PGO
#   ARCH=x86-64-v3 bash cpp/build.sh   chạy được trên mọi máy hỗ trợ AVX2 (dùng khi chép sang máy khác)
#   PGO=0 bash cpp/build.sh            hexudon.exe build thường, không qua PGO
# Bắt buộc -static trên Windows: không thì chương trình nạp libstdc++ của Git (msvcrt) và hỏng heap ngẫu nhiên.
set -e
cd "$(dirname "$0")"
ARCH="${ARCH:-native}"
# -Wa,-muse-unaligned-vector-move: Windows chỉ căn stack 16 byte, còn GCC với AVX (-march=native) ghi
# vmovdqa 32 byte lên stack nên crash ngẫu nhiên (GCC bug 54412). Đổi mọi lệnh vector căn lề thành không căn lề.
FLAGS="-std=c++17 -O3 -march=$ARCH -pthread -static -Wa,-muse-unaligned-vector-move"
# PGO cho hexudon.exe: build bản gắn đo profile, chạy vài ngày solver trên map có sẵn (cpp/pgo_train.py, cần Python),
# rồi build lại theo số liệu đo. Laptop i5-10300H: số vòng tìm kiếm trong 26 s tăng 3-14% tuỳ đề. Bước nào lỗi thì
# build thường như trước.
pgo_build() {
  local py
  py=$(for c in python python3; do command -v "$c" >/dev/null 2>&1 && "$c" -c "import json" >/dev/null 2>&1 && echo "$c" && break; done)
  [ -n "$py" ] || return 1
  rm -rf pgo_tmp && mkdir -p pgo_tmp &&
  g++ $FLAGS -fprofile-generate -fprofile-update=atomic -c hexudon.cpp -o pgo_tmp/hexudon.o &&
  g++ $FLAGS -fprofile-generate -o pgo_tmp/hexudon_gen.exe pgo_tmp/hexudon.o &&
  "$py" -X utf8 pgo_train.py pgo_tmp/hexudon_gen.exe pgo_tmp &&
  g++ $FLAGS -fprofile-use -fprofile-correction -Wno-missing-profile -c hexudon.cpp -o pgo_tmp/hexudon.o &&
  g++ $FLAGS -o hexudon.exe pgo_tmp/hexudon.o
}
if [ "${PGO:-1}" != "0" ] && pgo_build; then
  echo "built hexudon.exe (PGO, -march=$ARCH)"
else
  g++ $FLAGS -o hexudon.exe hexudon.cpp
  echo "built hexudon.exe (-march=$ARCH)"
fi
rm -rf pgo_tmp
g++ $FLAGS -o pair_study.exe pair_study.cpp
echo "built pair_study.exe (-march=$ARCH)"
# bản cho bản đồ lớn (tối đa 256 spot/loại)
g++ $FLAGS -DNW=4 -o hexudon_big.exe hexudon.cpp
echo "built hexudon_big.exe (NW=4)"
