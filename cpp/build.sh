#!/bin/bash
# Build solver C++ (Windows MinGW/winlibs hoặc Linux/macOS).
#   bash cpp/build.sh                  tối ưu cho CPU của máy đang build (-march=native)
#   ARCH=x86-64-v3 bash cpp/build.sh   chạy được trên mọi máy hỗ trợ AVX2 (dùng khi chép sang máy khác)
# Bắt buộc -static trên Windows: không thì chương trình nạp libstdc++ của Git (msvcrt) và hỏng heap ngẫu nhiên.
set -e
cd "$(dirname "$0")"
ARCH="${ARCH:-native}"
# -Wa,-muse-unaligned-vector-move: Windows chỉ căn stack 16 byte, còn GCC với AVX (-march=native) ghi
# vmovdqa 32 byte lên stack nên crash ngẫu nhiên (GCC bug 54412). Đổi mọi lệnh vector căn lề thành không căn lề.
FLAGS="-std=c++17 -O3 -march=$ARCH -pthread -static -Wa,-muse-unaligned-vector-move"
g++ $FLAGS -o hexudon.exe hexudon.cpp
g++ $FLAGS -o pair_study.exe pair_study.cpp
echo "built hexudon.exe pair_study.exe (-march=$ARCH)"
# bản cho bản đồ lớn (tối đa 256 spot/loại)
g++ $FLAGS -DNW=4 -o hexudon_big.exe hexudon.cpp
echo "built hexudon_big.exe (NW=4)"
