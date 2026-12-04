#!/bin/sh
# Builds both UF2s with arduino-cli and zips the package for sharing.
# Needs: arduino-cli with the rp2040:rp2040 core (Earle Philhower's) installed.
set -e
cd "$(dirname "$0")"
FQBN="rp2040:rp2040:generic_rp2350:variantchip=RP2350B,flash=16777216_0,freq=150"
OUT=${OUT:-build}
rm -rf "$OUT" && mkdir -p "$OUT/pkg/uf2"

arduino-cli compile --fqbn "$FQBN" --warnings all --output-dir "$OUT/hdmi" openspand_hdmi_test
arduino-cli compile --fqbn "$FQBN" --warnings all --output-dir "$OUT/dvi" \
    --build-property "compiler.cpp.extra_flags=-DSEND_HDMI=0" openspand_hdmi_test

cp "$OUT/hdmi/openspand_hdmi_test.ino.uf2" "$OUT/pkg/uf2/hdmi_test_hdmi_with_tone.uf2"
cp "$OUT/dvi/openspand_hdmi_test.ino.uf2" "$OUT/pkg/uf2/hdmi_test_dvi_picture_only.uf2"
cp -R openspand_hdmi_test README.md "$OUT/pkg/"
(cd "$OUT/pkg" && rm -f ../openspand_hdmi_test.zip && zip -qr ../openspand_hdmi_test.zip .)
echo "Package: $OUT/openspand_hdmi_test.zip"
