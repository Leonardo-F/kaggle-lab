#!/bin/sh
set -eu
d=experiments/v58-tools
cxx=${SANTA_CXX:-c++}
case "$(uname)" in
 Darwin) rpath=@loader_path ;;
 *) rpath='$ORIGIN' ;;
esac
kernel=${1:-rolling}
"$cxx" -O3 -std=c++20 -march=native "research/v68-short/$kernel.cpp" -L"$d" -lreg_compiler "-Wl,-rpath,$rpath" -o "$d/$kernel.new"
mv "$d/$kernel.new" "$d/$kernel"
