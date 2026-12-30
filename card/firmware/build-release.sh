#!/bin/bash
# Build the card's firmware and the files for a GitHub release.
#   card/firmware/build-release.sh [OUT_DIR]      (default card/firmware/dist)
# Needs git, zip, arduino-cli and arduino-pico 6.3.2 (card/README.md, Firmware).
# The build is repeatable: the same patch gives the same UF2, byte for byte.
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
OUT=${1:-$HERE/dist}
UPSTREAM=https://codeberg.org/NollKollTroll/OpenSpand.git
COMMIT=c50be4bd4558dc3396ee5a1b4c22ec126c9bd532      # OpenSpand_SW 0.51.4
CORE=6.3.2
FQBN=rp2040:rp2040:olimex_pico2xl:opt=Optimize3,usbstack=nousb

arduino-cli core list | grep -Eq "^rp2040:rp2040 +$CORE " || {
    echo "arduino-pico $CORE is not installed (see card/README.md, Firmware)" >&2; exit 1; }
WORK=$(mktemp -d); trap 'rm -rf "$WORK"' EXIT
mkdir -p "$OUT"; OUT=$(cd "$OUT" && pwd)
rm -f "$OUT"/openspand-card.uf2 "$OUT"/openspand-card-source.zip "$OUT"/SHA256SUMS

git clone -q "${OPENSPAND_REPO:-$UPSTREAM}" "$WORK/up"
git -C "$WORK/up" checkout -q "$COMMIT"
SRC=$WORK/openspand-card-source; mkdir "$SRC"
cp -R "$WORK/up/OpenSpand_SW" "$SRC/"
cp "$WORK/up/GPL3 license.txt" "$SRC/"
patch -s -d "$SRC/OpenSpand_SW" -p1 < "$HERE/card-pins.patch"
cp "$HERE/card-pins.patch" "$SRC/"
cat > "$SRC/README.txt" <<EOF
Source of openspand-card.uf2, the OpenSpand Card's firmware.

OpenSpand_SW is $UPSTREAM
at $COMMIT, with card-pins.patch already applied.
Licence: GPL 3 (GPL3 license.txt).

Build with arduino-pico $CORE:
  arduino-cli compile -b $FQBN --output-dir out OpenSpand_SW
EOF

arduino-cli compile -b "$FQBN" --output-dir "$WORK/out" "$SRC/OpenSpand_SW"
cp "$WORK/out/OpenSpand_SW.ino.uf2" "$OUT/openspand-card.uf2"
(cd "$WORK" && zip -qr -X "$OUT/openspand-card-source.zip" openspand-card-source)
(cd "$OUT" && shasum -a 256 openspand-card.uf2 openspand-card-source.zip | tee SHA256SUMS)
