#!/bin/sh
# Render docs/Kurzanleitung.md (German quick guide) to a PDF for releases.
#   tools/make_guide_pdf.sh [output.pdf]
# Needs pandoc and LibreOffice (markdown -> ODT -> PDF, no LaTeX required).
set -eu

ROOT=$(cd "$(dirname "$0")/.." && pwd)
SRC="$ROOT/docs/Kurzanleitung.md"
OUT=${1:-"$ROOT/dist/Wattfish-Kurzanleitung.pdf"}
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT

pandoc "$SRC" --from markdown --to odt -o "$TMP/Wattfish-Kurzanleitung.odt"
soffice --headless --convert-to pdf --outdir "$TMP" "$TMP/Wattfish-Kurzanleitung.odt" >/dev/null
mkdir -p "$(dirname "$OUT")"
mv "$TMP/Wattfish-Kurzanleitung.pdf" "$OUT"
echo "wrote $OUT"
