#!/usr/bin/env bash
# Reports the availability and versions of the components needed for the
# UERANSIM + Open5GS SUCI integration experiments. Read-only; changes nothing.
set -u
PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
OUT="$PROJECT_ROOT/environment/network_prerequisites.txt"
NR_UE="${NR_UE:-$(command -v nr-ue || true)}"
NR_GNB="${NR_GNB:-$(command -v nr-gnb || true)}"
UERANSIM_SRC="${UERANSIM_SRC:-$PROJECT_ROOT/repositories/UERANSIM}"

{
  echo "date_utc: $(date -u +%FT%TZ)"
  echo "kernel: $(uname -r)"
  echo "sctp_module_loaded: $(grep -qs '^sctp ' /proc/modules && echo yes || echo no)"
  echo "nr-ue: ${NR_UE:-not found}"
  echo "nr-gnb: ${NR_GNB:-not found}"
  if [ -n "$NR_UE" ]; then
    echo "nr-ue version: $("$NR_UE" --version 2>/dev/null | head -1)"
    if strings "$NR_UE" 2>/dev/null | grep -q "protectionScheme is 2"; then
      echo "nr-ue Profile B support: present (configuration validation string found)"
    else
      echo "nr-ue Profile B support: NOT detected; rebuild UERANSIM from a revision that includes ecies_profile_b.cpp"
    fi
  fi
  [ -d "$UERANSIM_SRC/.git" ] && echo "UERANSIM source commit: $(git -C "$UERANSIM_SRC" rev-parse HEAD)"
  for d in open5gs-amfd open5gs-udmd open5gs-ausfd; do
    p="$(command -v $d || true)"; echo "$d: ${p:-not found} $( [ -n "$p" ] && "$p" -v 2>/dev/null | head -1)"
  done
  for s in open5gs-amfd open5gs-udmd open5gs-ausfd open5gs-nrfd mongod; do
    st="$(systemctl is-active "$s" 2>/dev/null || true)"; echo "service $s: ${st:-unknown}"
  done
  echo "udm.yaml hnet entries:"; grep -A12 "hnet:" /etc/open5gs/udm.yaml 2>/dev/null | grep -E "id:|scheme:|key:" | sed 's/^/  /'
  echo "tshark: $(command -v tshark >/dev/null && tshark --version | head -1 || echo not found)"
  echo "dumpcap capabilities: $(getcap "$(command -v dumpcap 2>/dev/null)" 2>/dev/null || echo unknown)"
} | tee "$OUT"
echo "written: ${OUT#$PROJECT_ROOT/}"
