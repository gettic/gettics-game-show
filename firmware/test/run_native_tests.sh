#!/bin/sh
# Builds and runs the PC unit tests of the shared firmware logic with plain g++ (no PlatformIO needed).
# From Windows, in the code folder:  wsl -e sh firmware/test/run_native_tests.sh
set -e
HERE=$(cd "$(dirname "$0")/.." && pwd)
OUT=${TMPDIR:-/tmp}/gsb_fw_tests
mkdir -p "$OUT"
g++ -std=c++17 -O1 -g -Wall -Wextra -Werror -fsanitize=address,undefined \
    -I"$HERE/lib/gsb_core/src" -I"$HERE/test/native" \
    "$HERE"/lib/gsb_core/src/*.cpp "$HERE"/test/native/*.cpp -o "$OUT/gsb_tests"
"$OUT/gsb_tests"
