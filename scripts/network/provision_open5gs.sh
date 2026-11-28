#!/usr/bin/env bash
# Generates experimental home-network keys inside the project, renders UE
# configurations, installs the private keys into the Open5GS UDM key directory
# and restarts the UDM.
#
# Two installation targets are supported:
#   project-local Open5GS (packages/open5gs, built by install_lab.sh):
#       everything stays inside the project; no sudo is used.
#   system Open5GS (/etc/open5gs, e.g. distribution packages):
#       the privileged changes are listed and confirmed before sudo is used;
#       /etc/open5gs/udm.yaml and /etc/open5gs/hnet are backed up first.
# udm.yaml itself is not edited: the default Open5GS hnet section maps
# id 1 -> scheme 1 -> curve25519-1.key and id 2 -> scheme 2 -> secp256r1-2.key.
set -euo pipefail
PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
PY="${PY:-$PROJECT_ROOT/.venv/bin/python}"
LOCAL_ETC="$PROJECT_ROOT/packages/open5gs/etc/open5gs"
if [ -z "${UDM_YAML:-}" ] && [ -f "$LOCAL_ETC/udm.yaml" ]; then
  LOCAL=1; UDM_YAML="$LOCAL_ETC/udm.yaml"; HNET_DIR="$LOCAL_ETC/hnet"
else
  LOCAL=0; UDM_YAML="${UDM_YAML:-/etc/open5gs/udm.yaml}"; HNET_DIR="${HNET_DIR:-/etc/open5gs/hnet}"
fi

"$PY" "$PROJECT_ROOT/scripts/network/render_configs.py"
KEY_A="$(ls "$PROJECT_ROOT"/keys/profile_a/curve25519-*.key | head -1)"
KEY_B="$(ls "$PROJECT_ROOT"/keys/profile_b/secp256r1-*.key | head -1)"
ID_A="$(basename "$KEY_A" .key | sed 's/.*-//')"; ID_B="$(basename "$KEY_B" .key | sed 's/.*-//')"

check_mapping() {
  "$PY" - "$UDM_YAML" "$ID_A" "$ID_B" "$HNET_DIR" <<'EOF'
import sys, yaml
cfg = yaml.safe_load(open(sys.argv[1]))
ida, idb, d = int(sys.argv[2]), int(sys.argv[3]), sys.argv[4]
h = {e["id"]: e for e in (cfg.get("udm", {}) or {}).get("hnet", []) or []}
ok = (h.get(ida, {}).get("scheme") == 1 and h[ida]["key"] == f"{d}/curve25519-{ida}.key" and
      h.get(idb, {}).get("scheme") == 2 and h[idb]["key"] == f"{d}/secp256r1-{idb}.key")
sys.exit(0 if ok else 3)
EOF
}

[ -r "$UDM_YAML" ] || { echo "Cannot read $UDM_YAML. Build the lab first (scripts/run_all.sh network-install)."; exit 1; }
if ! check_mapping; then
  echo "The hnet section of $UDM_YAML does not map key ids $ID_A/$ID_B to $HNET_DIR/curve25519-$ID_A.key and secp256r1-$ID_B.key."
  echo "Edit udm.yaml accordingly (after a backup) and re-run."; exit 3
fi

TS="$(date -u +%Y%m%dT%H%M%SZ)"
BK="$PROJECT_ROOT/configs/open5gs/backups/$TS"
mkdir -p "$BK"

if [ "$LOCAL" -eq 1 ]; then
  cp -a "$UDM_YAML" "$BK/"; cp -a "$HNET_DIR" "$BK/hnet"; chmod -R go-rwx "$BK"
  install -m 600 "$KEY_A" "$HNET_DIR/curve25519-$ID_A.key"
  install -m 600 "$KEY_B" "$HNET_DIR/secp256r1-$ID_B.key"
  if [ -f "$PROJECT_ROOT/packages/run/udm.pid" ] && kill -0 "$(cat "$PROJECT_ROOT/packages/run/udm.pid")" 2>/dev/null; then
    bash "$PROJECT_ROOT/scripts/network/lab.sh" restart-nf udm
  fi
  echo "project-local Open5GS: keys installed in packages/open5gs/etc/open5gs/hnet (backup: ${BK#$PROJECT_ROOT/})"
else
  cat <<EOF
The following privileged changes will be made:
  - backup  $UDM_YAML and $HNET_DIR  ->  configs/open5gs/backups/$TS
  - replace $HNET_DIR/curve25519-$ID_A.key and $HNET_DIR/secp256r1-$ID_B.key with the project keys
  - sudo systemctl restart open5gs-udmd
EOF
  read -r -p "Proceed? [y/N] " ans
  [ "${ans:-N}" = "y" ] || { rmdir "$BK"; echo "Aborted; nothing outside the project was changed."; exit 0; }
  sudo cp -a "$UDM_YAML" "$BK/"; sudo cp -a "$HNET_DIR" "$BK/hnet"
  sudo chown -R "$(id -u):$(id -g)" "$BK"; chmod -R go-rwx "$BK"
  for pair in "$KEY_A:curve25519-$ID_A.key" "$KEY_B:secp256r1-$ID_B.key"; do
    src="${pair%%:*}"; dst="$HNET_DIR/${pair##*:}"
    if [ -e "$dst" ]; then mode="$(stat -c %a "$dst")"; owner="$(stat -c %u:%g "$dst")"; else mode=600; owner=0:0; fi
    sudo install -m "$mode" -o "${owner%%:*}" -g "${owner##*:}" "$src" "$dst"
  done
  sudo systemctl restart open5gs-udmd; sleep 2; systemctl is-active open5gs-udmd || true
  echo "Restore with: sudo cp -a $BK/hnet/. $HNET_DIR/ && sudo systemctl restart open5gs-udmd"
fi
cat > "$PROJECT_ROOT/logs/open5gs_provisioning_$TS.json" <<EOF
{"timestamp_utc": "$TS", "target": "$([ $LOCAL -eq 1 ] && echo project-local || echo system)", "backup": "${BK#$PROJECT_ROOT/}", "hnet_key_ids": {"profile_a": $ID_A, "profile_b": $ID_B}}
EOF
