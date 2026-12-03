#!/bin/sh
# Fetch the pinned third-party Python packages and unpack them into
# python/vendor/. Run on the host whenever a version below changes, then
# commit the result. pycryptodome (C extension) is only stored as sdist in
# third_party/ and compiled inside the Sailfish build target by the RPM spec.
set -eu

ROOT=$(cd "$(dirname "$0")/.." && pwd)
DL="$ROOT/third_party/dist"
VENDOR="$ROOT/python/vendor"

# --- common (pure Python) ---------------------------------------------------
COMMON="
certifi==2026.11.20
"

# --- provider: saic (MG / SAIC iSmart) --------------------------------------
SAIC_CLIENT="saic_ismart_client_ng==0.16.0"
SAIC_DEPS="
httpx==0.28.1
httpcore==1.0.9
h11==0.16.0
anyio==4.16.0
idna==3.20
typing_extensions==4.16.0
tenacity==9.2.1
dacite==1.9.3
"
PYCRYPTODOME="pycryptodome==3.24.1"

rm -rf "$DL" "$VENDOR"
mkdir -p "$DL" "$VENDOR"

# shellcheck disable=SC2086
python3 -m pip download -q --no-deps --only-binary=:all: \
    --python-version 3.11 --implementation py -d "$DL" $COMMON $SAIC_DEPS
# The client declares Python >= 3.12; we backport it below.
python3 -m pip download -q --no-deps --only-binary=:all: --ignore-requires-python \
    -d "$DL" "$SAIC_CLIENT"
python3 -m pip download -q --no-deps --no-binary=:all: -d "$DL" "$PYCRYPTODOME"

for whl in "$DL"/*.whl; do
    python3 -m zipfile -e "$whl" "$VENDOR"
done
# Drop metadata/bytecode we do not ship
rm -rf "$VENDOR"/*.dist-info "$VENDOR"/bin
find "$VENDOR" -name '__pycache__' -type d -prune -exec rm -rf {} +

python3 "$ROOT/third_party/patches/py311_backport.py" "$VENDOR"

mv "$DL"/pycryptodome-*.tar.gz "$ROOT/third_party/"
rm -rf "$DL"
echo "Vendored packages:"; ls "$VENDOR"
