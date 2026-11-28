"""Scans project files for personal identifiers, absolute home paths and
tool/platform branding. Exit status 1 if findings exist.

Extra terms (e.g. personal names) can be supplied with AUDIT_TERMS="a,b,c" or
--term; the current user name, host name and home directory are always checked.
"""
import argparse
import getpass
import os
import re
import socket
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# packages/: third-party builds; captures/: binary packet captures; backups/: exact copies of
# machine-specific configuration kept only for restoration (excluded from version control).
SKIP_DIRS = {".venv", ".git", "repositories", "references", "packages", "__pycache__", ".pytest_cache", "captures",
             "build", "backups"}
SANITIZE_ROOTS = ("logs",)
SANITIZE_EXT = {".log", ".txt", ".json"}
# apt repository listings ("Hit:1 https://..."), possibly preceded by an interactive prompt on the same line
APT_REPO = re.compile(r"(Hit|Get|Ign|Err):\d+\s+(https?|ftp)://\S+.*")
TEXT_EXT = {".py", ".md", ".txt", ".json", ".yaml", ".yml", ".sh", ".csv", ".tex", ".svg", ".toml", ".cpp", ".in", ".log", ".lock", ""}
BRANDING = [r"\bclaude\b", r"\banthropic\b", r"\bchatgpt\b", r"\bopenai\b", r"\bgpt-[0-9]", r"\bcopilot\b", r"\bgemini\b",
            r"\blanguage model\b", r"\bLLM\b", r"\bAI[- ]generated\b", r"\bai assistant\b", r"generated (with|by) (an )?(ai|assistant)"]


def sanitize_logs(min_age_s: float = 120.0) -> int:
    """Replace the home directory, user and host name in log files and drop apt
    repository listings. Files modified within min_age_s seconds (for example a
    log that is still being written by tee) are left untouched. Measurement
    data, captures and configuration backups are never modified."""
    import time

    home, user, host = str(Path.home()), getpass.getuser(), socket.gethostname()
    changed = 0
    now = time.time()
    for root in SANITIZE_ROOTS:
        for p in (ROOT / root).rglob("*"):
            if not p.is_file() or p.suffix not in SANITIZE_EXT or now - p.stat().st_mtime < min_age_s:
                continue
            if any(part in SKIP_DIRS for part in p.relative_to(ROOT).parts):
                continue
            text = p.read_text(errors="ignore")
            new = APT_REPO.sub("[apt repository listing removed]", text).replace(home, "~")
            for term, repl in ((user, "<user>"), (host, "<host>")):
                if term and len(term) > 2 and term not in {"root", "localhost"}:
                    new = re.sub(re.escape(term), repl, new, flags=re.I)
            if new != text:
                p.write_text(new)
                changed += 1
    return changed


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--term", action="append", default=[])
    ap.add_argument("--sanitize", action="store_true", help="scrub personal paths from logs before auditing")
    args = ap.parse_args(argv)
    if args.sanitize:
        print(f"sanitized log files: {sanitize_logs()}")
    terms = {getpass.getuser(), socket.gethostname(), str(Path.home())}
    terms |= {t.strip() for t in os.environ.get("AUDIT_TERMS", "").split(",") if t.strip()} | set(args.term)
    terms = {t for t in terms if len(t) > 2 and t not in {"root", "localhost"}}
    # (pattern, category). Findings report only file, line and category so that
    # the audit output itself never reproduces the identifier it detected.
    pats = [(re.compile(re.escape(t), re.I), "identity term") for t in terms]
    pats += [(re.compile(p, re.I), f"branding pattern {p}") for p in BRANDING]
    pats.append((re.compile(r"/home/[a-z_][a-z0-9_-]*/", re.I), "absolute home path"))
    findings = []
    for p in ROOT.rglob("*"):
        if any(part in SKIP_DIRS for part in p.relative_to(ROOT).parts):
            continue
        rel = str(p.relative_to(ROOT))
        for pat, cat in pats:
            if pat.search(p.name):
                findings.append((rel, 0, f"file name: {cat}"))
        if not p.is_file() or p.suffix not in TEXT_EXT or p.stat().st_size > 20_000_000 or p.name == "audit_anonymity.py":
            continue
        try:
            text = p.read_text(errors="ignore")
        except OSError:
            continue
        for n, line in enumerate(text.splitlines(), 1):
            for pat, cat in pats:
                if pat.search(line):
                    findings.append((rel, n, cat))
    out = ROOT / "results" / "validation" / "anonymity_audit.txt"
    out.parent.mkdir(parents=True, exist_ok=True)
    findings = sorted(set(findings))
    body = "\n".join(f"{f}:{n}: {c}" for f, n, c in findings) or "no findings"
    out.write_text(f"terms checked: {len(terms)} identity terms, {len(BRANDING)} branding patterns, home-path pattern\n{body}\n")
    print(body)
    return 1 if findings else 0


if __name__ == "__main__":
    raise SystemExit(main())
