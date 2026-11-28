#!/usr/bin/env bash
# Repeated UE registrations with SUCI Profile A and Profile B against a running
# Open5GS core and UERANSIM gNB, one packet capture per trial.
#
# Preconditions (checked): Open5GS services active, nr-gnb running and connected
# to the AMF, subscriber provisioned, keys installed (provision_open5gs.sh),
# tshark/dumpcap able to capture on the loopback interface without root
# (Wireshark group membership) - otherwise the script asks before using sudo.
#
# nr-ue is started without TUN setup privileges where possible; the registration
# procedure itself does not need root. Captures go to captures/profile_<x>/.
set -euo pipefail
PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
PY="${PY:-$PROJECT_ROOT/.venv/bin/python}"
NR_UE="${NR_UE:-$(command -v nr-ue || echo "$PROJECT_ROOT/repositories/UERANSIM/build/nr-ue")}"
TRIALS="${TRIALS:-$("$PY" -c "import yaml;print(yaml.safe_load(open('$PROJECT_ROOT/configs/experiment.yaml'))['network']['trials_per_profile'])")}"
TIMEOUT="${TIMEOUT:-20}"
IFACE="${IFACE:-lo}"
ORDER="${ORDER:-alternate}"   # alternate: A,B,A,B,...

[ -x "$NR_UE" ] || { echo "nr-ue not found; set NR_UE=/path/to/nr-ue"; exit 1; }
command -v tshark >/dev/null || { echo "tshark not found"; exit 1; }
for f in ue-profile-a.yaml ue-profile-b.yaml; do
  [ -f "$PROJECT_ROOT/configs/ueransim/generated/$f" ] || { echo "missing $f; run scripts/run_all.sh network-provision"; exit 1; }
done
pgrep -x nr-gnb >/dev/null || { echo "nr-gnb is not running; start the lab with scripts/run_all.sh lab-start"; exit 1; }

CAP_PREFIX=()
if ! dumpcap -D >/dev/null 2>&1 || ! dumpcap -i "$IFACE" -a duration:1 -w /dev/null -q 2>/dev/null; then
  read -r -p "Packet capture needs elevated privileges on this host. Use sudo for tshark? [y/N] " a
  [ "${a:-N}" = "y" ] || exit 1
  CAP_PREFIX=(sudo)
  sudo -v   # cache credentials now; tshark is later started in the background
fi

LOG="$PROJECT_ROOT/logs/network_experiment_$(date -u +%Y%m%dT%H%M%SZ).log"
echo "trials per profile: $TRIALS, timeout: ${TIMEOUT}s, interface: $IFACE" | tee "$LOG"

run_trial() {
  local prof="$1" trial="$2"
  local dir="$PROJECT_ROOT/captures/profile_${prof}"; mkdir -p "$dir"
  local pcap="$dir/trial_$(printf %03d "$trial").pcapng"
  [ -s "$pcap" ] && { echo "skip existing $pcap" >>"$LOG"; return; }
  # Capture to /tmp first: a root-owned capture process may not be allowed to
  # write into the user's home directory (AppArmor, home permissions).
  local tmp="/tmp/suci_capture_${prof}_$(printf %03d "$trial")_$$.pcapng"
  local caplog="$dir/trial_$(printf %03d "$trial").capture.log"
  "${CAP_PREFIX[@]}" tshark -i "$IFACE" -f "sctp" -w "$tmp" -q >/dev/null 2>"$caplog" &
  local cap=$!
  for _ in $(seq 1 50); do grep -q "Capturing on" "$caplog" 2>/dev/null && break; sleep 0.1; done
  if ! grep -q "Capturing on" "$caplog" 2>/dev/null; then
    echo "capture did not start for profile=$prof trial=$trial; see ${caplog#$PROJECT_ROOT/}" | tee -a "$LOG"
    tail -3 "$caplog"
  fi
  sleep 0.5
  local uelog="$dir/trial_$(printf %03d "$trial").ue.log"
  local start; start="$(date +%s.%N)"
  timeout "$TIMEOUT" "$NR_UE" -c "$PROJECT_ROOT/configs/ueransim/generated/ue-profile-${prof}.yaml" >"$uelog" 2>&1 &
  local ue=$!
  local ok=0
  for _ in $(seq 1 $((TIMEOUT * 10))); do
    if grep -qE "Initial Registration is successful|Registration is successful" "$uelog" 2>/dev/null; then ok=1; break; fi
    if grep -qiE "registration reject|authentication reject|SUCI.*fail" "$uelog" 2>/dev/null; then break; fi
    sleep 0.1
  done
  sleep 1; kill "$ue" 2>/dev/null || true; wait "$ue" 2>/dev/null || true
  sleep 0.5; "${CAP_PREFIX[@]}" kill -INT "$cap" 2>/dev/null || true; wait "$cap" 2>/dev/null || true
  sleep 0.3
  if "${CAP_PREFIX[@]}" test -s "$tmp"; then
    "${CAP_PREFIX[@]}" cp "$tmp" "$pcap" && "${CAP_PREFIX[@]}" rm -f "$tmp"
    if [ ${#CAP_PREFIX[@]} -gt 0 ]; then sudo chown "$(id -u):$(id -g)" "$pcap"; fi
    chmod 644 "$pcap"
  else
    echo "no capture written for profile=$prof trial=$trial; see ${caplog#$PROJECT_ROOT/}" | tee -a "$LOG"
  fi
  printf '%s profile=%s trial=%s ue_log_success=%s start=%s\n' "$(date -u +%FT%TZ)" "$prof" "$trial" "$ok" "$start" | tee -a "$LOG"
  sleep 2   # allow AMF/UDM context release before the next trial
}

for t in $(seq 1 "$TRIALS"); do
  if [ "$ORDER" = "alternate" ] && [ $((t % 2)) -eq 0 ]; then
    run_trial b "$t"; run_trial a "$t"
  else
    run_trial a "$t"; run_trial b "$t"
  fi
done
echo "captures in captures/profile_a and captures/profile_b; analyse with scripts/run_all.sh network-analyze" | tee -a "$LOG"
