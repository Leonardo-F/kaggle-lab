#!/bin/sh
# From competitions/santa-2026. Keep earlier research binaries intact.
set -eu
d=experiments/v58-tools
mkdir -p "$d"
cxx=${SANTA_CXX:-c++}
case "$(uname)" in
    Darwin) rpath=@loader_path ;;
    *) rpath='$ORIGIN' ;;
esac
if [ "${1:-}" = reference ]; then
    "$cxx" -O3 -std=c++17 -fPIC -shared research/v21/reg_compiler.cpp -o "$d/libreg_compiler.so"
    src=research/v21/v21_triwalk_pro.cpp
    dst="$d/reference"
else
    src=research/v58-exchange/${1:-exchange}.cpp
    dst="$d/${1:-exchange}"
fi
"$cxx" -O3 -std=c++20 "$src" -L"$d" -lreg_compiler "-Wl,-rpath,$rpath" -o "$dst.new"
mv "$dst.new" "$dst"
