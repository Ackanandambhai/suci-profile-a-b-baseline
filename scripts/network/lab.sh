#!/usr/bin/env bash
# Starts, stops and reports the project-local 5G SA laboratory without root:
# MongoDB, the Open5GS network functions needed for registration, and the
# UERANSIM gNB. SMF/UPF are not started: the experiments measure registration,
# not PDU sessions, and the UPF would need root for its TUN interface.
#
# usage: lab.sh start | stop | status | restart-nf <nf>
set -uo pipefail
PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
PY="${PY:-$PROJECT_ROOT/.venv/bin/python}"
PKG="$PROJECT_ROOT/packages"
O="$PKG/open5gs"
U="$PROJECT_ROOT/repositories/UERANSIM/build"
RUN="$PKG/run"
LOGD="$PROJECT_ROOT/logs/lab"
NFS=(nrf scp ausf udm udr pcf nssf bsf amf)
mkdir -p "$RUN" "$LOGD" "$PKG/mongodb/data"

alive() { [ -f "$RUN/$1.pid" ] && kill -0 "$(cat "$RUN/$1.pid")" 2>/dev/null; }

start_nf() {
  local nf="$1"
  alive "$nf" && return 0
  "$O/bin/open5gs-${nf}d" -c "$O/etc/open5gs/${nf}.yaml" >"$LOGD/${nf}.out" 2>&1 &
  echo $! >"$RUN/$nf.pid"
  sleep 0.7
  alive "$nf" || { echo "open5gs-${nf}d failed to start; see logs/lab/${nf}.out"; tail -5 "$LOGD/${nf}.out"; return 1; }
}

stop_one() {
  local n="$1"
  if alive "$n"; then kill "$(cat "$RUN/$n.pid")" 2>/dev/null; sleep 0.3; fi
  rm -f "$RUN/$n.pid"
}

case "${1:-status}" in
  start)
    grep -qs '^sctp ' /proc/modules || echo "WARNING: sctp module not loaded (run: sudo modprobe sctp)"
    if ! alive mongod; then
      "$PKG/mongodb/bin/mongod" --dbpath "$PKG/mongodb/data" --bind_ip 127.0.0.1 --port 27017 \
        --logpath "$LOGD/mongod.log" --logappend >/dev/null 2>&1 &
      echo $! >"$RUN/mongod.pid"
    fi
    for _ in $(seq 1 30); do
      "$PY" -c "import pymongo;pymongo.MongoClient('mongodb://127.0.0.1/',serverSelectionTimeoutMS=500).admin.command('ping')" 2>/dev/null && break
      sleep 0.5
    done
    "$PY" -c "import pymongo;pymongo.MongoClient('mongodb://127.0.0.1/',serverSelectionTimeoutMS=1000).admin.command('ping')" \
      && echo "mongod running" || { echo "mongod did not start; see logs/lab/mongod.log"; exit 1; }
    for nf in "${NFS[@]}"; do start_nf "$nf" || exit 1; done
    echo "open5gs NFs running: ${NFS[*]}"
    if ! alive gnb; then
      "$U/nr-gnb" -c "$PROJECT_ROOT/configs/ueransim/reference-open5gs-gnb.yaml" >"$LOGD/gnb.log" 2>&1 &
      echo $! >"$RUN/gnb.pid"
    fi
    for _ in $(seq 1 30); do grep -q "NG Setup procedure is successful" "$LOGD/gnb.log" && break; sleep 0.5; done
    if grep -q "NG Setup procedure is successful" "$LOGD/gnb.log"; then
      echo "gNB connected to AMF (NG Setup successful)"
    else
      echo "gNB did not complete NG Setup; see logs/lab/gnb.log and logs/lab/amf.out"; tail -5 "$LOGD/gnb.log"; exit 1
    fi
    ;;
  stop)
    stop_one gnb
    for (( i=${#NFS[@]}-1; i>=0; i-- )); do stop_one "${NFS[$i]}"; done
    stop_one mongod
    echo "laboratory stopped"
    ;;
  status)
    for n in mongod "${NFS[@]}" gnb; do printf '%-7s %s\n' "$n" "$(alive "$n" && echo running || echo stopped)"; done
    ;;
  restart-nf)
    stop_one "$2"; start_nf "$2" && echo "open5gs-${2}d restarted"
    ;;
  *) echo "usage: $0 start|stop|status|restart-nf <nf>"; exit 1 ;;
esac
