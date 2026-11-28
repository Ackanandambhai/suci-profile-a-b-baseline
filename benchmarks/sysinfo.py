"""Collection of host, software and run-condition metadata (anonymised)."""
from __future__ import annotations

import getpass
import json
import os
import platform
import socket
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import psutil

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _anonymise(text: str) -> str:
    for secret in {getpass.getuser(), socket.gethostname(), str(Path.home())}:
        if secret and len(secret) > 1:
            text = text.replace(secret, "<redacted>")
    return text


def cpu_model() -> str:
    try:
        for line in Path("/proc/cpuinfo").read_text().splitlines():
            if line.startswith("model name"):
                return line.split(":", 1)[1].strip()
    except OSError:
        pass
    return platform.processor() or "unknown"


def os_release() -> str:
    try:
        for line in Path("/etc/os-release").read_text().splitlines():
            if line.startswith("PRETTY_NAME="):
                return line.split("=", 1)[1].strip('"')
    except OSError:
        pass
    return platform.platform()


def run_conditions() -> dict:
    """Snapshot of conditions that influence latency measurements."""
    out = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "loadavg_1_5_15": list(os.getloadavg()),
        "cpu_percent_system": psutil.cpu_percent(interval=0.2),
    }
    freq = psutil.cpu_freq()
    out["cpu_freq_mhz"] = {"current": freq.current, "min": freq.min, "max": freq.max} if freq else None
    temps = {}
    try:
        for name, entries in (psutil.sensors_temperatures() or {}).items():
            vals = [e.current for e in entries if e.current is not None]
            if vals:
                temps[name] = max(vals)
    except (AttributeError, OSError):
        pass
    out["max_temperature_c_by_sensor"] = temps or None
    gov = Path("/sys/devices/system/cpu/cpu0/cpufreq/scaling_governor")
    out["cpu_governor"] = gov.read_text().strip() if gov.exists() else None
    turbo = Path("/sys/devices/system/cpu/intel_pstate/no_turbo")
    out["intel_no_turbo"] = turbo.read_text().strip() if turbo.exists() else None
    return out


def software_versions() -> dict:
    import cryptography
    from cryptography.hazmat.backends.openssl import backend

    versions = {
        "python": sys.version.split()[0],
        "python_implementation": platform.python_implementation(),
        "cryptography": cryptography.__version__,
        "cryptography_openssl": backend.openssl_version_text(),
    }
    for mod in ("numpy", "pandas", "scipy", "matplotlib", "psutil", "pytest", "yaml"):
        try:
            versions[mod] = __import__(mod).__version__
        except Exception:  # noqa: BLE001
            versions[mod] = None
    try:
        versions["system_openssl"] = subprocess.run(["openssl", "version"], capture_output=True, text=True).stdout.strip()
    except OSError:
        versions["system_openssl"] = None
    return versions


def host_info() -> dict:
    vm = psutil.virtual_memory()
    return {
        "cpu_model": cpu_model(),
        "logical_cpus": psutil.cpu_count(logical=True),
        "physical_cores": psutil.cpu_count(logical=False),
        "memory_gib": round(vm.total / 2**30, 2),
        "os": os_release(),
        "kernel": platform.release(),
        "machine": platform.machine(),
        "virtualised": _virtualisation(),
    }


def _virtualisation() -> str | None:
    try:
        r = subprocess.run(["systemd-detect-virt"], capture_output=True, text=True)
        return r.stdout.strip() or None
    except OSError:
        return None


def collect() -> dict:
    return json.loads(_anonymise(json.dumps({"host": host_info(), "software": software_versions(), "conditions": run_conditions()})))


if __name__ == "__main__":
    print(json.dumps(collect(), indent=2))
