"""Machine-readable stage tracking (logs/progress.json) for resumable execution.

usage: progress.py done <stage> [note] | progress.py is-done <stage> | progress.py show | progress.py reset <stage>
"""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

PATH = Path(__file__).resolve().parents[1] / "logs" / "progress.json"


def load():
    return json.loads(PATH.read_text()) if PATH.exists() else {"stages": {}}


def save(d):
    PATH.parent.mkdir(parents=True, exist_ok=True)
    PATH.write_text(json.dumps(d, indent=2) + "\n")


def main(argv):
    d = load()
    cmd = argv[1] if len(argv) > 1 else "show"
    if cmd == "done":
        d["stages"][argv[2]] = {"completed_utc": datetime.now(timezone.utc).isoformat(), "note": " ".join(argv[3:])}
        save(d)
    elif cmd == "is-done":
        return 0 if argv[2] in d["stages"] else 1
    elif cmd == "reset":
        d["stages"].pop(argv[2], None)
        save(d)
    else:
        print(json.dumps(d, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
