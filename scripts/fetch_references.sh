#!/usr/bin/env bash
# Downloads the authoritative specifications into references/ and records
# version, URL, retrieval date and SHA-256 in references/manifest.json.
# Idempotent: existing files are kept and re-hashed.
set -euo pipefail
PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
REF="$PROJECT_ROOT/references"; mkdir -p "$REF"
PY="${PY:-$PROJECT_ROOT/.venv/bin/python}"

latest_3gpp() {  # $1 = series dir, $2 = spec dir, $3 = file prefix
  curl -fsSL "https://www.3gpp.org/ftp/Specs/archive/$1/$2/" \
    | grep -oE "$3-[a-z0-9]{3}\.zip" | sort -u | tail -1
}

declare -A URLS
# TS 33.501 pinned to the release whose Annex C.4 data the test vectors were checked against.
URLS[3GPP_TS_33.501_v19.7.0.zip]="https://www.3gpp.org/ftp/Specs/archive/33_series/33.501/33501-j70.zip"
URLS[ETSI_TS_133501_V19.7.0.pdf]="https://www.etsi.org/deliver/etsi_ts/133500_133599/133501/19.07.00_60/ts_133501v190700p.pdf"
f23003="$(latest_3gpp 23_series 23.003 23003 || true)"; [ -n "$f23003" ] && URLS["3GPP_TS_23.003_$f23003"]="https://www.3gpp.org/ftp/Specs/archive/23_series/23.003/$f23003"
f24501="$(latest_3gpp 24_series 24.501 24501 || true)"; [ -n "$f24501" ] && URLS["3GPP_TS_24.501_$f24501"]="https://www.3gpp.org/ftp/Specs/archive/24_series/24.501/$f24501"
URLS[RFC7748.txt]="https://www.rfc-editor.org/rfc/rfc7748.txt"
URLS[SEC1_v2.pdf]="https://www.secg.org/sec1-v2.pdf"
URLS[SEC2_v2.pdf]="https://www.secg.org/sec2-v2.pdf"
URLS[NIST_SP_800-38A.pdf]="https://nvlpubs.nist.gov/nistpubs/Legacy/SP/nistspecialpublication800-38a.pdf"
URLS[NIST_FIPS_203.pdf]="https://nvlpubs.nist.gov/nistpubs/FIPS/NIST.FIPS.203.pdf"
URLS[NIST_FIPS_198-1.pdf]="https://nvlpubs.nist.gov/nistpubs/FIPS/NIST.FIPS.198-1.pdf"
URLS[NIST_SP_800-186.pdf]="https://nvlpubs.nist.gov/nistpubs/SpecialPublications/NIST.SP.800-186.pdf"
URLS[NIST_SP_800-57pt1r5.pdf]="https://nvlpubs.nist.gov/nistpubs/SpecialPublications/NIST.SP.800-57pt1r5.pdf"

for name in "${!URLS[@]}"; do
  if [ ! -s "$REF/$name" ]; then
    echo "downloading $name"
    curl -fsSL --retry 3 -o "$REF/$name.part" "${URLS[$name]}" && mv "$REF/$name.part" "$REF/$name" || { rm -f "$REF/$name.part"; echo "  failed: ${URLS[$name]}"; }
  fi
done

for name in "${!URLS[@]}"; do echo "$name=${URLS[$name]}"; done > "$REF/.urls"
"$PY" - "$REF" <<'EOF'
import datetime, hashlib, json, sys
from pathlib import Path
ref = Path(sys.argv[1]); mf = ref / "manifest.json"
man = json.loads(mf.read_text()) if mf.exists() else {}
urls = dict(l.split("=", 1) for l in (ref / ".urls").read_text().splitlines() if "=" in l)
for f in sorted(p for p in ref.iterdir() if p.is_file() and p.suffix in {".zip", ".pdf", ".txt"}):
    e = man.get(f.name, {})
    e.update(sha256=hashlib.sha256(f.read_bytes()).hexdigest(), bytes=f.stat().st_size, url=urls.get(f.name, e.get("url")))
    e.setdefault("retrieved_utc", datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d"))
    man[f.name] = e
mf.write_text(json.dumps(man, indent=2) + "\n")
print(f"references/manifest.json: {len(man)} documents hashed")
EOF
# Extract TS 33.501 for re-verification of the Annex C.4 vectors if the archive is present.
if [ -s "$REF/3GPP_TS_33.501_v19.7.0.zip" ]; then
  mkdir -p "$REF/ts33501" && (cd "$REF/ts33501" && unzip -oq ../3GPP_TS_33.501_v19.7.0.zip)
fi
