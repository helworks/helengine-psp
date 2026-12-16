#!/bin/bash
set -eu
cd /tuning/ram
c++ -std=c++17 -Wall -Werror -O2 test.cpp -o /tmp/test-ram
for mib in 32 64 76 93 128; do HELWORKS_PSP_RAM=$mib /tmp/test-ram; done
for invalid in 0 032 127 256; do
    if HELWORKS_PSP_RAM=$invalid /tmp/test-ram 2>/dev/null; then exit 1; fi
done
