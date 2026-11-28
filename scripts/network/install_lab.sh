#!/usr/bin/env bash
# Builds a single-host 5G SA laboratory inside the project directory:
#   - UERANSIM   from repositories/UERANSIM (pinned commit)  -> repositories/UERANSIM/build/
#   - Open5GS    from repositories/open5gs  (pinned commit)  -> packages/open5gs/  (meson prefix)
#   - MongoDB    Community Server tarball                    -> packages/mongodb/
#   - pymongo    into the project virtual environment (subscriber provisioning)
#
# System-level actions (each listed and confirmed before use of sudo):
#   - apt packages required to compile Open5GS/UERANSIM and to capture (tshark)
#   - loading the SCTP kernel module for the current boot (modprobe, not persistent)
# Nothing else outside the project directory is modified. No Docker is used.
set -euo pipefail
PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
PY="${PY:-$PROJECT_ROOT/.venv/bin/python}"
PKG="$PROJECT_ROOT/packages"
U_SRC="$PROJECT_ROOT/repositories/UERANSIM"
O_SRC="$PROJECT_ROOT/repositories/open5gs"
O_PREFIX="$PKG/open5gs"
JOBS="${JOBS:-$(nproc)}"
mkdir -p "$PKG" "$PROJECT_ROOT/logs/lab"

ask() { local a; read -r -p "$1 [y/N] " a; [ "${a:-N}" = "y" ]; }

# ---------------------------------------------------------------- 1. apt packages
APT_PKGS=(build-essential cmake ninja-build meson pkg-config flex bison git curl
          python3-setuptools python3-wheel
          libsctp-dev lksctp-tools libgnutls28-dev libgcrypt20-dev libssl-dev
          libmongoc-dev libbson-dev libyaml-dev libnghttp2-dev libmicrohttpd-dev
          libcurl4-gnutls-dev libtins-dev libtalloc-dev libidn-dev tshark)
missing=()
for p in "${APT_PKGS[@]}"; do dpkg -s "$p" >/dev/null 2>&1 || missing+=("$p"); done
if [ ${#missing[@]} -gt 0 ]; then
  echo "System packages required to build the laboratory (not yet installed):"
  printf '  %s\n' "${missing[@]}"
  echo "Command: sudo apt-get update && sudo apt-get install -y <packages above>"
  if ask "Install these packages with sudo now?"; then
    sudo apt-get update
    sudo DEBIAN_FRONTEND=noninteractive apt-get install -y "${missing[@]}"
  else
    echo "Stopped: the laboratory cannot be compiled without these packages."; exit 1
  fi
else
  echo "all required system packages present"
fi

# ---------------------------------------------------------------- 2. SCTP module
if ! grep -qs '^sctp ' /proc/modules; then
  if modinfo sctp >/dev/null 2>&1; then
    if ask "Load the SCTP kernel module for this boot (sudo modprobe sctp)?"; then sudo modprobe sctp; fi
  else
    echo "The SCTP kernel module is not available. It is usually provided by"
    echo "  linux-modules-extra-$(uname -r)"
    if ask "Install it with sudo apt-get install -y linux-modules-extra-$(uname -r) and load it?"; then
      sudo apt-get install -y "linux-modules-extra-$(uname -r)" && sudo modprobe sctp
    fi
  fi
fi
grep -qs '^sctp ' /proc/modules && echo "sctp module loaded" || echo "WARNING: sctp module not loaded; NGAP (gNB-AMF) will not work"

# ---------------------------------------------------------------- 3. sources
[ -d "$U_SRC/.git" ] && [ -d "$O_SRC/.git" ] || bash "$PROJECT_ROOT/scripts/fetch_repositories.sh"

# ---------------------------------------------------------------- 4. UERANSIM
if [ ! -x "$U_SRC/build/nr-ue" ] || [ ! -x "$U_SRC/build/nr-gnb" ]; then
  echo "building UERANSIM ($(git -C "$U_SRC" rev-parse --short HEAD)) with $JOBS jobs"
  # Equivalent to the project makefile, without the CodeBlocks extra generator
  # (removed in recent CMake) and with a policy floor for bundled libraries.
  cmake -S "$U_SRC" -B "$U_SRC/cmake-build-release" -DCMAKE_BUILD_TYPE=Release -DCMAKE_POLICY_VERSION_MINIMUM=3.5
  cmake --build "$U_SRC/cmake-build-release" --target nr-gnb nr-ue nr-cli --parallel "$JOBS"
  mkdir -p "$U_SRC/build"
  cp "$U_SRC/cmake-build-release/nr-gnb" "$U_SRC/cmake-build-release/nr-ue" "$U_SRC/cmake-build-release/nr-cli" "$U_SRC/build/"
fi
"$U_SRC/build/nr-ue" --version 2>/dev/null | sed -n 1p || true

# ---------------------------------------------------------------- 5. Open5GS
if [ ! -x "$O_PREFIX/bin/open5gs-amfd" ]; then
  echo "building Open5GS ($(git -C "$O_SRC" rev-parse --short HEAD)) into packages/open5gs"
  if [ ! -f "$O_SRC/build/build.ninja" ]; then
    meson setup "$O_SRC/build" "$O_SRC" --prefix="$O_PREFIX" --libdir=lib
  fi
  ninja -C "$O_SRC/build" -j "$JOBS"
  ninja -C "$O_SRC/build" install
fi
"$O_PREFIX/bin/open5gs-amfd" -v 2>/dev/null | sed -n 1p || true

# ---------------------------------------------------------------- 6. MongoDB
if [ ! -x "$PKG/mongodb/bin/mongod" ]; then
  echo "resolving MongoDB Community Server tarball"
  URL_SHA="$("$PY" - <<'EOF'
import json, os, re, urllib.request
override = os.environ.get("MONGO_URL")
if override:
    print(override, ""); raise SystemExit
osr = dict(l.split("=", 1) for l in open("/etc/os-release").read().splitlines() if "=" in l)
ver = osr.get("VERSION_ID", "").strip('"').replace(".", "")
targets = [f"ubuntu{ver}", "ubuntu2404"]
try:
    data = json.load(urllib.request.urlopen("https://downloads.mongodb.org/full.json", timeout=60))
except Exception as e:
    raise SystemExit(f"MongoDB release index not reachable ({e}). Open https://www.mongodb.com/try/download/community, "
                     "choose Ubuntu 26.04 x64 / tgz, copy the download link and re-run with MONGO_URL=<link>")
def key(v): return tuple(int(x) for x in re.findall(r"\d+", v["version"])[:3])
for target in targets:
    for v in sorted((v for v in data["versions"] if v.get("production_release")), key=key, reverse=True):
        for d in v.get("downloads", []):
            if d.get("target") == target and d.get("arch") == "x86_64" and d.get("edition") in ("targeted", "base"):
                a = d.get("archive", {})
                if a.get("url"):
                    print(a["url"], a.get("sha256", "")); raise SystemExit
raise SystemExit("no MongoDB tarball found for " + ", ".join(targets) + "; set MONGO_URL")
EOF
)"
  URL="${URL_SHA%% *}"; SHA="${URL_SHA#* }"
  echo "downloading $URL"
  curl -fL --retry 3 -o "$PKG/mongodb.tgz" "$URL"
  if [ -n "$SHA" ] && [ "$SHA" != "$URL" ]; then
    (cd "$PKG" && echo "$SHA  mongodb.tgz" | sha256sum -c -)
  fi
  mkdir -p "$PKG/mongodb"
  tar -xzf "$PKG/mongodb.tgz" -C "$PKG/mongodb" --strip-components=1
  echo "{\"url\": \"$URL\", \"sha256\": \"$SHA\"}" > "$PKG/mongodb/SOURCE.json"
  rm -f "$PKG/mongodb.tgz"
fi
"$PKG/mongodb/bin/mongod" --version 2>/dev/null | sed -n 1p || true

# ---------------------------------------------------------------- 7. pymongo
"$PY" -m pip install --quiet "pymongo>=4.6,<5"

# ---------------------------------------------------------------- 8. record versions
"$PY" - "$PROJECT_ROOT" <<'EOF'
import json, subprocess, sys
from pathlib import Path
root = Path(sys.argv[1])
def out(cmd):
    try: return subprocess.run(cmd, capture_output=True, text=True).stdout.strip().splitlines()[0]
    except Exception: return None
info = {
    "ueransim_commit": out(["git", "-C", str(root / "repositories/UERANSIM"), "rev-parse", "HEAD"]),
    "ueransim_version": out([str(root / "repositories/UERANSIM/build/nr-ue"), "--version"]),
    "open5gs_commit": out(["git", "-C", str(root / "repositories/open5gs"), "rev-parse", "HEAD"]),
    "open5gs_version": out([str(root / "packages/open5gs/bin/open5gs-amfd"), "-v"]),
    "mongodb_version": out([str(root / "packages/mongodb/bin/mongod"), "--version"]),
    "tshark_version": out(["tshark", "--version"]),
    "cmake_version": out(["cmake", "--version"]),
    "meson_version": out(["meson", "--version"]),
}
(root / "environment" / "lab_versions.json").write_text(json.dumps(info, indent=2) + "\n")
print(json.dumps(info, indent=2))
EOF
echo "laboratory installed; next: scripts/run_all.sh lab-start"
