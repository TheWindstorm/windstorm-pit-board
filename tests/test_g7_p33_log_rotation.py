"""P33 (G7): `logs/pitboard.log` is rotated at 1 MB and 3 old files are kept, also when several hooks write at
once; no line is lost or split by a rotation.

Every hook in every session adds a line (seen: about 21 KB in an hour and a half on one shared workstation), and
until this row no code rotated the file. Uninstall's count of the rotated files is tested with the other census
tests (tests/test_g18_3_uninstall.py).
"""
import os
import re
import stat
import subprocess
import sys

import pytest

from pitboard import hooks as H

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MB = 1024 * 1024


@pytest.fixture
def logs(tmp_path, monkeypatch):
    monkeypatch.setenv("PITBOARD_HOME", str(tmp_path / "pb"))
    monkeypatch.setenv("PITBOARD_MACHINE", "studio-1")
    d = tmp_path / "pb" / "logs"
    d.mkdir(parents=True, mode=0o700)
    os.chmod(tmp_path / "pb", 0o700)
    return d


def fill(path, mark, size):
    """A log of exactly `size` bytes, every line marked."""
    line = f"2026-11-25T00:00:00.000Z stop lane-{mark} idle v=0.1.4 step=5\n".encode()
    body = line * (size // len(line))
    body += b"x" * (size - len(body) - 1) + b"\n" if len(body) < size else b""
    with open(path, "wb") as f:
        f.write(body)
    os.chmod(path, 0o600)
    return body


def test_G7_P33_the_log_is_rotated_at_1_mb_and_three_old_files_are_kept(logs):
    assert (getattr(H, "LOG_MAX", None), getattr(H, "LOG_KEPT", None)) == (MB, 3)
    log = logs / "pitboard.log"
    fill(log, "small", MB - 1)                               # under the bound: the line is added, nothing rotates
    H.log("stop", "api", "idle")
    assert sorted(os.listdir(logs)) == ["pitboard.log"] and log.stat().st_size > MB - 1

    kept = {}
    for n in range(1, 6):                                    # five full logs, one after the other
        kept[n] = fill(log, f"full{n}", MB)
        H.log("stop", "api", f"after-full{n}")
        assert log.read_text().count("\n") == 1 and f"after-full{n} " in log.read_text()      # a new file, one line
        want = ["pitboard.log"] + [f"pitboard.log.{k}" for k in range(1, min(n, 3) + 1)]
        assert sorted(os.listdir(logs)) == want, (n, sorted(os.listdir(logs)))
    for k, n in ((1, 5), (2, 4), (3, 3)):                    # the newest three, each whole; the two before are gone
        old = logs / f"pitboard.log.{k}"
        assert old.read_bytes() == kept[n], (k, n)           # byte for byte what the log held when it was full
        assert stat.S_IMODE(old.stat().st_mode) == 0o600
    assert stat.S_IMODE(log.stat().st_mode) == 0o600
    with open(os.path.join(ROOT, "README.md"), encoding="utf-8") as f:       # the README names it as what stays, and
        said = " ".join(f.read().split())                                    # says the bound
    for words in ("the log of what Pit Board did on this computer (`logs/`", "`logs/pitboard.log` is rotated at 1 MB, "
                  "and the three files before it are kept beside it (`pitboard.log.1` to `pitboard.log.3`)"):
        assert words in said, words


WRITER = """
import sys
from pitboard import hooks as H
H.LOG_MAX, H.LOG_KEPT = 20000, 10 ** 6       # a small file so many rotations happen; every old file kept, to count
for i in range(int(sys.argv[2])):
    H.log("stop", "lane", f"w{sys.argv[1]}-{i:05d}")
"""
LINE = re.compile(r"[0-9T:.Z-]+ stop lane (w[0-9]+-[0-9]{5}) v=[0-9.]+ step=\S+")


def test_G7_P33_no_line_is_lost_or_split_when_several_hooks_write_through_rotations(logs):
    """Eight writers at once, 1500 lines each, through some hundred rotations: every line is in the files exactly
    once and whole, and no file was rotated before it reached the bound (two writers never rotate the same file)."""
    writers, each = 8, 1500
    env = dict(os.environ, PYTHONPATH=ROOT, PYTHONDONTWRITEBYTECODE="1")
    procs = [subprocess.Popen([sys.executable, "-c", WRITER, str(w), str(each)], env=env, stdin=subprocess.DEVNULL,
                              stderr=subprocess.PIPE, text=True) for w in range(writers)]
    for p in procs:
        _, err = p.communicate(timeout=240)
        assert p.returncode == 0, err
    names = sorted(os.listdir(logs))
    assert len(names) > 20 and all(re.fullmatch(r"pitboard\.log(\.[0-9]+)?", n) for n in names), names
    seen, bad = {}, []
    for n in names:
        text = (logs / n).read_text()
        assert text.endswith("\n"), n
        for ln in text.splitlines():
            m = LINE.fullmatch(ln)
            if m:
                seen[m.group(1)] = seen.get(m.group(1), 0) + 1
            else:
                bad.append(ln)
        if n != "pitboard.log":
            assert (logs / n).stat().st_size >= 20000, (n, (logs / n).stat().st_size)     # never rotated early
    assert bad == [], bad[:3]
    want = {f"w{w}-{i:05d}" for w in range(writers) for i in range(each)}
    assert set(seen) == want and set(seen.values()) == {1}, (len(seen), len(want))
