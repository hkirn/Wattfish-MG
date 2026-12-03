#!/bin/sh
# Fetch the pinned third-party Python packages and unpack them into
# python/vendor/. Run on the host whenever a version below changes, then
# commit the result.
#
# Not handled here:
# - saic_ismart_client_ng itself: git submodule third_party/saic-python-client-ng,
#   copied + backported to Python 3.11 at build time by tools/build_saic.py
# - pycryptodome (C extension): stored as sdist in third_party/ and compiled
#   inside the Sailfish build target by the RPM spec
set -eu

ROOT=$(cd "$(dirname "$0")/.." && pwd)
DL="$ROOT/third_party/dist"
VENDOR="$ROOT/python/vendor"

# --- common (pure Python) ---------------------------------------------------
COMMON="
certifi==2026.11.20
"

# --- provider: saic (MG / SAIC iSmart): dependencies of the client ----------
# Keep in line with third_party/saic-python-client-ng/pyproject.toml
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
python3 -m pip download -q --no-deps --no-binary=:all: -d "$DL" "$PYCRYPTODOME"

for whl in "$DL"/*.whl; do
    python3 -m zipfile -e "$whl" "$VENDOR"
done
# Keep the license texts (python/vendor/LICENSES/<name>/), then drop the
# remaining metadata/bytecode we do not ship
python3 "$ROOT/tools/collect_licenses.py" dist-info "$VENDOR"
rm -rf "$VENDOR"/*.dist-info "$VENDOR"/bin
find "$VENDOR" -name '__pycache__' -type d -prune -exec rm -rf {} +

mv "$DL"/pycryptodome-*.tar.gz "$ROOT/third_party/"
rm -rf "$DL"
echo "Vendored packages:"; ls "$VENDOR"
