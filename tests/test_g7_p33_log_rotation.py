"""P33 (G7): `logs/pitboard.log` is rotated at 1 MB and 3 old files are kept, also when several hooks write at
once; no line is lost or split by a rotation.

Every hook in every session adds a line (seen: about 21 KB in an hour and a half on one shared workstation), and
until this row no code rotated the file. Uninstall's count of the rotated files is tested with the other census
tests (tests/test_g18_3_uninstall.py).
"""
import json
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


def own_mode(path):
    """600 on Linux and macOS. Windows has no POSIX mode (os.chmod there only sets or clears read-only, and os.stat
    gives 666 for every file that can be written), so 600 is neither claimed nor read there: the file is not
    read-only. Who can open it on Windows is set by its folder's access list (P213)."""
    mode = stat.S_IMODE(path.stat().st_mode)
    return bool(mode & stat.S_IWRITE) if os.name == "nt" else mode == 0o600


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
        assert own_mode(old), (k, oct(old.stat().st_mode))
    assert own_mode(log), oct(log.stat().st_mode)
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
LINE = re.compile(r"[0-9T:.Z-]+ stop lane (w[0-9]+-[0-9]{5}) v=[0-9.]+(?:-dev)? step=\S+")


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


ROAD = r"""
import os, sys
for name in (("ctypes", "msvcrt") if os.name != "nt" else ("fcntl",)):
    sys.modules[name] = None                 # the other system's modules: an import of one fails at once
from pitboard import hooks as H
log = os.path.join(os.environ["PITBOARD_HOME"], "logs", "pitboard.log")
with open(log, "wb") as f:
    f.write(b"x" * (H.LOG_MAX - 1) + b"\n")
H.log("stop", "api", "after-full")
import json
print(json.dumps([sorted(os.listdir(os.path.dirname(log))), open(log, "rb").read().count(b"\n"),
                  sorted(n for n in ("ctypes", "msvcrt", "fcntl") if sys.modules.get(n) is not None)]))
"""


def test_G7_P212_each_system_rotates_the_log_by_its_own_road_only(logs):
    """P212: on Windows the rotation lock is a named mutex and the log is opened through kernel32; on Linux and macOS
    the lock is flock on the logs folder. Each road rotates a full log with the other system's modules out of reach,
    so nothing of the Windows road is imported on Linux or macOS (and none of flock's on Windows); run on every leg."""
    env = dict(os.environ, PYTHONPATH=ROOT, PYTHONDONTWRITEBYTECODE="1")
    out = subprocess.run([sys.executable, "-c", ROAD], env=env, stdin=subprocess.DEVNULL, capture_output=True,
                         text=True, timeout=60)
    assert out.returncode == 0, out.stderr
    names, lines, loaded = json.loads(out.stdout)
    assert names == ["pitboard.log", "pitboard.log.1"] and lines == 1, out.stdout
    if os.name == "nt":
        assert {"ctypes", "msvcrt"} <= set(loaded) and "fcntl" not in loaded, loaded
    else:
        assert "ctypes" not in loaded and "msvcrt" not in loaded and "fcntl" in loaded, loaded


TWO = """
import sys
from pitboard import hooks as H
H.LOG_MAX, H.LOG_KEPT = 20000, int(sys.argv[3])
H._rotate = H._win_rotate                    # Windows' rotation road on every system, its lock real
for i in range(int(sys.argv[2])):
    H.log("stop", "lane", f"w{sys.argv[1]}-{i:05d}")
"""


@pytest.mark.parametrize("kept", [10 ** 6, 3])
def test_G7_P212_two_rotations_at_once_take_one_lock_and_no_file_goes_early(logs, kept):
    """P212: on Windows every sign-in of the person rotates under one lock (a byte range is held by the open file in
    the system, not by a sign-in), so two shifts never run at once. Here several writers in their own processes take
    that rotation road, its lock real, through many rotations. Every old file was full when it moved (no early
    rotation, which is what would let a kept file go early), at most LOG_KEPT + 1 old files are seen at any read,
    and with every file kept each line is there exactly once and whole."""
    import threading
    writers, each = 4, 1500
    env = dict(os.environ, PYTHONPATH=ROOT, PYTHONDONTWRITEBYTECODE="1")
    most, done = [0], threading.Event()

    def watch():
        while not done.is_set():
            try:
                most[0] = max(most[0], sum(1 for n in os.listdir(logs) if n.startswith("pitboard.log.")))
            except OSError:
                pass

    seer = threading.Thread(target=watch)
    seer.start()
    try:
        procs = [subprocess.Popen([sys.executable, "-c", TWO, str(w), str(each), str(kept)], env=env,
                                  stdin=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True) for w in range(writers)]
        for p in procs:
            _, err = p.communicate(timeout=240)
            assert p.returncode == 0, err
    finally:
        done.set()
        seer.join()
    names = sorted(os.listdir(logs))
    old = [n for n in names if n != "pitboard.log"]
    assert all(re.fullmatch(r"pitboard\.log(\.[0-9]+)?", n) for n in names), names
    assert most[0] <= min(kept, 10 ** 6) + 1 and len(old) <= kept, (most[0], len(old))
    early = [(n, (logs / n).stat().st_size) for n in old if (logs / n).stat().st_size < 20000]
    assert early == [], early                                         # every old file was full when it moved
    if kept == 3:
        assert [f"pitboard.log.{k}" for k in (1, 2, 3)] == sorted(old), old
        return
    seen, bad = {}, []
    for n in names:
        for ln in (logs / n).read_text().splitlines():
            m = LINE.fullmatch(ln)
            if m:
                seen[m.group(1)] = seen.get(m.group(1), 0) + 1
            else:
                bad.append(ln)
    assert bad == [], bad[:3]
    want = {f"w{w}-{i:05d}" for w in range(writers) for i in range(each)}
    assert set(seen) == want and set(seen.values()) == {1}, (len(seen), len(want))


BYTE = """
import os, sys
from pitboard import hooks as H, lane as L, store
what = sys.argv[1]
if what == "map":                            # the lane map's own lock, byte 0, at once
    try:
        with store.LaneLock(None, timeout=0, path=L.map_lock_path()):
            sys.exit(0)
    except store.LaneBusy:
        sys.exit(7)
if what == "byte":                           # the rotation's byte, at once
    try:
        with store.LaneLock(None, timeout=0, path=L.map_lock_path(), offset=H.ROTATE_BYTE):
            sys.exit(0)
    except store.LaneBusy:
        sys.exit(7)
log = os.path.join(os.environ["PITBOARD_HOME"], "logs", "pitboard.log")     # "rotate": a full log, by the road
with open(log, "wb") as f:
    f.write(b"x" * (H.LOG_MAX - 1) + b"\\n")
H._win_rotate(log)
sys.exit(0 if os.path.exists(log + ".1") else 7)
"""


@pytest.mark.skipif(os.name != "nt", reason="msvcrt.locking's byte ranges are Windows'; off Windows flock is whole-file")
def test_G7_P212_on_windows_the_rotation_byte_and_the_map_byte_never_stop_each_other(logs):
    """P212: on an EMPTY lanes.json.lock (byte 1 is past its end), the rotation's byte is locked and let go twice in a
    row in one process and is then free to another process at once (the same byte is let go that was locked); a map
    holder on byte 0 and a rotation on byte 1 both get in, either way round; two holders of byte 1 stop each other."""
    from pitboard import lane as L, store
    env = dict(os.environ, PYTHONPATH=ROOT, PYTHONDONTWRITEBYTECODE="1")

    def child(what):
        out = subprocess.run([sys.executable, "-c", BYTE, what], env=env, stdin=subprocess.DEVNULL,
                             capture_output=True, text=True, timeout=60)
        assert out.returncode in (0, 7), out.stderr
        return out.returncode == 0

    lock = L.map_lock_path()
    open(lock, "wb").close()
    assert os.path.getsize(lock) == 0                     # every byte locked below is past the file's end
    for _ in range(2):
        with store.LaneLock(None, timeout=0, path=lock, offset=H.ROTATE_BYTE):
            pass
    assert child("byte"), "the rotation's byte, let go twice, was not free to another process"
    with store.LaneLock(None, timeout=0, path=lock):                          # a map holder (a busy add)
        assert child("rotate"), "a map holder stopped a rotation"
    os.remove(logs / "pitboard.log.1")
    with store.LaneLock(None, timeout=0, path=lock, offset=H.ROTATE_BYTE):   # a rotation going on
        assert child("map"), "a rotation stopped the lane map"
        assert not child("byte") and not child("rotate"), "two rotations went at once"
    assert os.path.getsize(lock) == 0                                         # nothing was written to the file
