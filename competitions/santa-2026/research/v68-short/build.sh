#!/bin/sh
set -eu
d=experiments/v58-tools
cxx=${SANTA_CXX:-c++}
case "$(uname)" in
 Darwin) rpath=@loader_path ;;
 *) rpath='$ORIGIN' ;;
esac
kernel=${1:-rolling}
source_name=$kernel
if [ "$kernel" = guide74 ]; then source_name=guide; fi
"$cxx" -O3 -std=c++20 -march=native "research/v68-short/$source_name.cpp" -L"$d" -lreg_compiler "-Wl,-rpath,$rpath" -o "$d/$kernel.new"
mv "$d/$kernel.new" "$d/$kernel"
