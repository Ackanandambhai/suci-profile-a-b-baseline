#!/usr/bin/env bash
# Single entry point for the SUCI baseline study. Stages are idempotent and
# recorded in logs/progress.json; completed stages are skipped unless --force.
#
# usage: scripts/run_all.sh [--force] <stage> [<stage> ...]
# stages:
#   setup             project-local virtual environment, dependency lock, system info
#   references        download specifications, record SHA-256 (network access)
#   repositories      clone UERANSIM and Open5GS at the recorded commits
#   validate          pytest suite (official vectors + negative tests) and report
#   interop           build UERANSIM SUCI harness and cross-check (needs repositories, g++)
#   bench-smoke       100 iterations x 1 run
#   bench-preliminary 1,000 iterations x 5 runs
#   bench-final       10,000 iterations x 5 runs (+ resource profiling)
#   analyze           statistics, tables and figures for every available label
#   network-check     report UERANSIM/Open5GS/tshark availability (read-only)
#   network-install   build UERANSIM + Open5GS + MongoDB inside the project (asks before apt/sudo)
#   lab-start/lab-stop start or stop MongoDB, Open5GS NFs and the gNB (no root)
#   network-subscriber provision the synthetic subscriber in the Open5GS database
#   network-provision generate keys, render configs, optionally install into Open5GS (asks first)
#   network-run       repeated registrations with packet capture
#   network-analyze   parse captures, cross-check SUCIs, registration statistics
#   audit             anonymity/branding audit of generated material
#   all               setup validate bench-smoke bench-preliminary bench-final analyze audit
set -euo pipefail
PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$PROJECT_ROOT"
mkdir -p logs results/validation
PY="$PROJECT_ROOT/.venv/bin/python"
export PY
FORCE=0
[ "${1:-}" = "--force" ] && { FORCE=1; shift; }
[ $# -ge 1 ] || { sed -n '2,28p' "$0"; exit 1; }
CFG() { "$PY" -c "import yaml;d=yaml.safe_load(open('configs/experiment.yaml'));print($1)"; }

stage() {  # stage <name> <command...>
  local name="$1"; shift
  if [ $FORCE -eq 0 ] && [ -x "$PY" ] && "$PY" scripts/progress.py is-done "$name"; then
    echo "== $name: already completed (use --force to repeat)"; return 0
  fi
  echo "== $name: start $(date -u +%FT%TZ)"
  local log="logs/${name}_$(date -u +%Y%m%dT%H%M%SZ).log"
  # Non-interactive stages: replace the home directory by ~ before anything is
  # logged, so that tracebacks and tool messages do not record personal paths.
  # Interactive stages (they prompt for confirmation) are logged unfiltered so
  # that prompts appear immediately.
  local filter=(sed -u "s|$HOME|~|g")
  case "$name" in network-provision|network-run|network-install) filter=(cat) ;; esac
  if "$@" 2>&1 | "${filter[@]}" | tee "$log"; then
    "$PY" scripts/progress.py done "$name" "log=$log"
    echo "== $name: done"
  else
    echo "== $name: FAILED (see $log)"; return 1
  fi
}

bench() {  # bench <label> <iterations> <runs>
  "$PY" benchmarks/latency_benchmark.py --label "$1" --iterations "$2" --runs "$3" \
      --warmup "$(CFG "d['benchmark']['warmup']")" --seed "$(CFG "d['benchmark']['seed']")"
  "$PY" benchmarks/resource_profile.py --label "$1" --iterations "$2" --runs "$3"
}

validate() {
  "$PY" -m pytest -q --junitxml=results/validation/pytest_junit.xml
  "$PY" scripts/generate_validation_report.py
}

analyze() {
  for d in results/raw/*/; do
    l="$(basename "$d")"; [ -f "$d/metadata.json" ] && "$PY" benchmarks/analyze_results.py --label "$l"
  done
}

require_validated() {
  "$PY" scripts/progress.py is-done validate || { echo "run the 'validate' stage first: benchmarking requires passing validation"; exit 1; }
}

for s in "$@"; do
  case "$s" in
    setup)             FORCE_SAVE=$FORCE; [ -x "$PY" ] || FORCE=1; stage setup bash environment/setup_environment.sh; FORCE=$FORCE_SAVE ;;
    references)        stage references bash scripts/fetch_references.sh ;;
    repositories)      stage repositories bash scripts/fetch_repositories.sh ;;
    validate)          stage validate validate ;;
    interop)           stage interop "$PY" interop/run_ueransim_interop.py ;;
    bench-smoke)       require_validated; stage bench-smoke bench smoke "$(CFG "d['benchmark']['smoke_iterations']")" 1 ;;
    bench-preliminary) require_validated; stage bench-preliminary bench preliminary "$(CFG "d['benchmark']['preliminary_iterations']")" "$(CFG "d['benchmark']['runs']")" ;;
    bench-final)       require_validated; stage bench-final bench final "$(CFG "d['benchmark']['final_iterations']")" "$(CFG "d['benchmark']['runs']")" ;;
    analyze)           FORCE_SAVE=$FORCE; FORCE=1; stage analyze analyze; FORCE=$FORCE_SAVE ;;
    network-check)     FORCE_SAVE=$FORCE; FORCE=1; stage network-check bash scripts/network/check_prerequisites.sh; FORCE=$FORCE_SAVE ;;
    network-install)   stage network-install bash scripts/network/install_lab.sh ;;
    lab-start)         FORCE_SAVE=$FORCE; FORCE=1; stage lab-start bash scripts/network/lab.sh start; FORCE=$FORCE_SAVE ;;
    lab-stop)          FORCE_SAVE=$FORCE; FORCE=1; stage lab-stop bash scripts/network/lab.sh stop; FORCE=$FORCE_SAVE ;;
    network-subscriber) FORCE_SAVE=$FORCE; FORCE=1; stage network-subscriber "$PY" scripts/network/add_subscriber.py; FORCE=$FORCE_SAVE ;;
    network-provision) stage network-provision bash scripts/network/provision_open5gs.sh ;;
    network-run)       stage network-run bash scripts/network/run_registration_experiment.sh ;;
    network-analyze)   FORCE_SAVE=$FORCE; FORCE=1; stage network-analyze "$PY" benchmarks/analyze_captures.py; FORCE=$FORCE_SAVE ;;
    audit)             FORCE_SAVE=$FORCE; FORCE=1; stage audit "$PY" scripts/audit_anonymity.py --sanitize; FORCE=$FORCE_SAVE ;;
    all)               bash "$0" $([ $FORCE -eq 1 ] && echo --force) setup validate bench-smoke bench-preliminary bench-final analyze audit ;;
    *) echo "unknown stage: $s"; exit 1 ;;
  esac
done
