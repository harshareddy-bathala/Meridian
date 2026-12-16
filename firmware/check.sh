#!/usr/bin/env bash
# Bench proposal only. Exercise simulated positions and compile, never upload.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
build=$(mktemp -d)
trap 'rm -rf "$build"' EXIT
revision=e9d0ef3c17c492cc0c0d749c286ee74b1b870c6f
digest=2a5df59c3f2f413053e40e16f55fa2c062023f7ad2ace6eac6ae40a9f79b3836
archive=${PARSER_ARCHIVE:-$build/parser.tgz}
if [[ -z ${PARSER_ARCHIVE:-} ]]; then
    curl --fail --silent --show-error --location \
        "https://codeload.github.com/yapiolibs/hamlib-rotctl-easycomm-parser/tar.gz/$revision" \
        -o "$archive"
fi
printf '%s  %s\n' "$digest" "$archive" | sha256sum --check >&2
mkdir "$build/parser"
tar -xzf "$archive" --strip-components=1 -C "$build/parser"
cd "$build"
# Upstream uses PlatformIO. Supply only the metadata Arduino CLI needs.
cat > parser/library.properties <<'META'
name=HamlibRotctlEasycommParser
version=0.1.3
author=Raoul Rubien
maintainer=Raoul Rubien
sentence=EasyComm parser
paragraph=Parser for the simulated rotator bench.
category=Communication
url=https://github.com/yapiolibs/hamlib-rotctl-easycomm-parser
architectures=*
META
cc -std=gnu11 -Iparser/src -c parser/src/impl/*.c
c++ -std=c++17 -Wall -Wextra -Werror -Iparser/src "$here/bench.cpp" ./*.o -o bench
# Exercise Hamlib's paired set, single-axis reads, stop, malformed and
# out-of-range pairs, ignored commands, overflow recovery and a fresh set.
{
    printf 'AZ\nEL\r\nAZ35.5 EL10.1\nSA SE \nAZ\nEL\n'
    printf 'AZ90.0 EL91.0\nAZ360.1 EL10.0\nAZ45.0 EL1.0x\nAZ12.0\n'
    printf 'AZ99.0 EL2.0\0x\nOP1,1\n%064dAZ99.0 EL2.0\nAZ\nEL\n' 0
    printf 'AZ360.0 EL90.0\r\nAZ\nEL\n'
} | ./bench > actual
diff -u - actual <<'EXPECTED'
AZ0.0
EL0.0
AZ35.5
EL10.1
AZ35.5
EL10.1
AZ360.0
EL90.0
EXPECTED
if [[ ${1:-} == --hamlib ]]; then
    python "$here/round_trip.py" "$build/bench"
fi
arduino-cli compile -j 2 --fqbn arduino:renesas_uno:unor4wifi \
    --library "$build/parser" --build-path "$build/uno" "$here/rotator"
