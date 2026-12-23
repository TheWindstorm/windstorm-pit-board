"""Writes tests/fixtures/last-release-rows.json: the rows of the newest release, each with its test's name and whether
it had a proven line. Run it once after each release's tag:  python3 tests/release_rows.py v0.1.6"""
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KEPT = os.path.join(ROOT, "tests", "fixtures", "last-release-rows.json")


def kept_form(release, rows):
    return {"release": release, "rows": [{"id": r["id"], "test": r.get("test") or "",
                                          "proven": bool(str(r.get("proven") or "").strip())} for r in rows]}


def main(tag):
    text = subprocess.run(["git", "-C", ROOT, "show", f"refs/tags/{tag}:PROMISES.json"], check=True, timeout=60,
                          stdin=subprocess.DEVNULL, stdout=subprocess.PIPE).stdout.decode("utf-8")
    kept = kept_form(tag.lstrip("v"), json.loads(text)["rows"])
    lines = ",\n".join("  " + json.dumps(r) for r in kept["rows"])
    with open(KEPT, "w", encoding="utf-8", newline="\n") as f:
        f.write('{"release": %s, "rows": [\n%s\n]}\n' % (json.dumps(kept["release"]), lines))
    print(f"{KEPT}: {len(kept['rows'])} rows of {tag}")


if __name__ == "__main__":
    main(sys.argv[1])
