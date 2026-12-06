#!/usr/bin/env bash
# install.sh - create a virtualenv, install the toolkit's Python dependencies, optionally build LibreDWG (DWG output).
#   ./install.sh                   core dependencies into ./.venv
#   ./install.sh --optional        + OCR / regional / interop extras (requirements-optional.txt)
#   ./install.sh --libredwg        + build LibreDWG 0.15 from the official GNU tarball into ./opt/libredwg
#   ./install.sh --test            run the tests when done
# LibreDWG is GPL-3.0. It is built and run as a SEPARATE EXTERNAL PROGRAM (dxf2dwg / dwg2dxf); this toolkit never links to it.
# Build needs: a C compiler, make, curl (or wget), xz. Takes a few minutes.  Nothing is installed system-wide.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"; cd "$HERE"
OPT=0; LDWG=0; TEST=0
for a in "$@"; do case "$a" in --optional) OPT=1;; --libredwg) LDWG=1;; --test) TEST=1;; -h|--help) sed -n 2,10p "$0"; exit 0;; *) echo "unknown option $a" >&2; exit 2;; esac; done

PY="${PYTHON:-python3}"
"$PY" -c 'import sys; assert sys.version_info >= (3, 10), "Python 3.10+ needed"' 
[ -d .venv ] || "$PY" -m venv .venv
. .venv/bin/activate
python -m pip install --quiet --upgrade pip
python -m pip install --quiet -r requirements.txt
[ "$OPT" = 1 ] && python -m pip install --quiet -r requirements-optional.txt || true

if [ "$LDWG" = 1 ]; then
  if [ -x opt/libredwg/bin/dxf2dwg ]; then echo "LibreDWG already built in opt/libredwg"; else
    V=0.15; T="libredwg-$V.tar.xz"; mkdir -p opt/src && cd opt/src
    [ -f "$T" ] || { command -v curl >/dev/null && curl -fLO "https://ftp.gnu.org/gnu/libredwg/$T" || wget "https://ftp.gnu.org/gnu/libredwg/$T"; }
    tar xf "$T" && cd "libredwg-$V"
    ./configure --prefix="$HERE/opt/libredwg" --disable-bindings --disable-docs > ../configure.log 2>&1
    make -j"$(nproc 2>/dev/null || echo 2)" > ../make.log 2>&1 && make install > ../install.log 2>&1
    cd "$HERE"; echo "LibreDWG installed: $HERE/opt/libredwg/bin/dxf2dwg"
  fi
  echo "export LIBREDWG_BIN=$HERE/opt/libredwg/bin   # (dxf_export.py also finds opt/libredwg automatically)"
fi

if [ "$TEST" = 1 ]; then LIBREDWG_BIN="$HERE/opt/libredwg/bin" python tests/run_all.py; fi
echo "Done. Activate with:  source .venv/bin/activate    then try:  python -m design_from_brief examples/briefs/ranch_3bd_1600.json -o out/ranch"
