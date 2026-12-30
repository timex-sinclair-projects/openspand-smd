#!/bin/bash
# Put a release's firmware where the page looks for it.
#   build-payload.sh TAG FIRMWARE.uf2 [SITE_DIR]
# writes SITE_DIR/release/{openspand-card.uf2,manifest.json}. SITE_DIR is this
# folder by default, for trying the page locally (release/ is gitignored).
set -euo pipefail
TAG=$1 UF2=$2 SITE=${3:-$(cd "$(dirname "$0")" && pwd)}
mkdir -p "$SITE/release"
cp "$UF2" "$SITE/release/openspand-card.uf2"
python3 - "$TAG" "$SITE/release" <<'PY'
import hashlib, json, pathlib, sys
tag, out = sys.argv[1], pathlib.Path(sys.argv[2])
data = (out / "openspand-card.uf2").read_bytes()
json.dump({
    "version": tag,
    "uf2": "openspand-card.uf2",
    "size": len(data),
    "sha256": hashlib.sha256(data).hexdigest(),
    "source_url": f"https://github.com/timex-sinclair-projects/openspand-smd/releases/tag/{tag}",
}, open(out / "manifest.json", "w"), indent=2)
PY
