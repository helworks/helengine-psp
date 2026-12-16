#!/bin/sh
set -eu
umask 022
for target in card disc; do
    mkdir "/work/$target"
    cd "/work/$target"
    cp /src/Makefile /src/media.c .
    if [ "$target" = disc ]; then export MODE=-DWITH_UMD; fi
    make > build.log
    psp-nm media.elf | awk '$3=="report"{print $1}' > address
    test -s address
done
