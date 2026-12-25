"""P329 (G2.1), issue #487: on Windows, every folder Pit Board makes takes the access list of the folder it is made in.

Seen 2026-12-18 on Windows 11 Pro: setup run over an administrator's ssh login (an elevated token) made Pit Board's
home with a protected access list (SYSTEM, Administrators and OWNER RIGHTS, owner Administrators), and the same
person's ordinary windows could not open it. Pit Board asked for its folders with mode 700, and Python releases with
the fix for CVE-2024-4030 turn os.mkdir's mode 700 into that list on Windows (3.12.4 and later, 3.13 and later, and
some security releases of older lines); tempfile.mkdtemp asks for 700 too, and the launcher refresh moves its files
from such a folder into the home, and a file moved within one volume keeps the list it had.

CI's Windows runners run elevated, so a test that only opened these folders would pass there either way. These tests
READ the list Windows keeps (GetNamedSecurityInfoW): each folder and file must hold the list a folder or file made
there with no mode asked gets, and no folder's list may be protected. On every Windows Python: whether that Python
turns mode 700 into a list is said by the probe below as a warning, in the run's warnings summary.
On Linux and macOS the home and its folders stay 700, and so does the refresh's own folder.
"""
import ast
import json
import os
import shutil
import stat
import subprocess
import sys
import warnings

import pytest

from pitboard import __version__, stablecopy as SC, store

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
V = __version__
WINDOWS = pytest.mark.skipif(os.name != "nt", reason="Windows keeps who may open a folder in its access list")
POSIX = pytest.mark.skipif(os.name == "nt", reason="Linux and macOS keep each folder's mode bits")
SE_DACL_PROTECTED = 0x1000

if os.name == "nt":
    import ctypes
    from ctypes import wintypes

    _adv = ctypes.WinDLL("advapi32", use_last_error=True)
    _k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _adv.GetNamedSecurityInfoW.argtypes = [wintypes.LPCWSTR, ctypes.c_int, wintypes.DWORD, ctypes.c_void_p,
                                           ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p), ctypes.c_void_p,
                                           ctypes.POINTER(ctypes.c_void_p)]
    _adv.GetNamedSecurityInfoW.restype = wintypes.DWORD
    _adv.GetSecurityDescriptorControl.argtypes = [ctypes.c_void_p, ctypes.POINTER(wintypes.WORD),
                                                  ctypes.POINTER(wintypes.DWORD)]
    _adv.GetSecurityDescriptorControl.restype = wintypes.BOOL
    _adv.ConvertSecurityDescriptorToStringSecurityDescriptorW.argtypes = [
        ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, ctypes.POINTER(ctypes.c_void_p), ctypes.c_void_p]
    _adv.ConvertSecurityDescriptorToStringSecurityDescriptorW.restype = wintypes.BOOL
    _k32.LocalFree.argtypes = [ctypes.c_void_p]
    _k32.LocalFree.restype = ctypes.c_void_p


def acl(path):
    """(protected, the access list in SDDL) as Windows itself keeps them for this folder or file."""
    psd, pdacl = ctypes.c_void_p(), ctypes.c_void_p()
    err = _adv.GetNamedSecurityInfoW(str(path), 1, 4, None, None, ctypes.byref(pdacl), None, ctypes.byref(psd))
    if err:                                                  # SE_FILE_OBJECT, DACL_SECURITY_INFORMATION
        raise ctypes.WinError(err)
    try:
        ctl, rev = wintypes.WORD(), wintypes.DWORD()
        if not _adv.GetSecurityDescriptorControl(psd, ctypes.byref(ctl), ctypes.byref(rev)):
            raise ctypes.WinError(ctypes.get_last_error())
        text = ctypes.c_void_p()
        if not _adv.ConvertSecurityDescriptorToStringSecurityDescriptorW(psd, 1, 4, ctypes.byref(text), None):
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            sddl = ctypes.wstring_at(text.value)
        finally:
            _k32.LocalFree(text)
    finally:
        _k32.LocalFree(psd)
    return bool(ctl.value & SE_DACL_PROTECTED), sddl


def plain_folder(parent):
    """The list a folder made in this parent with no mode asked takes."""
    p = os.path.join(str(parent), "made-with-no-mode")
    os.mkdir(p)
    try:
        return acl(p)
    finally:
        os.rmdir(p)


def plain_file(parent):
    p = os.path.join(str(parent), "made-with-no-mode.txt")
    with open(p, "wb") as f:
        f.write(b"x")
    try:
        return acl(p)
    finally:
        os.unlink(p)


def own_entry(folder):
    """An entry for this account itself, handed down, as a person's own profile folder has. pytest's own folders are
    made with mode 700, so on a Python that turns it into a list every folder above the test's home holds the very
    entries of that list; with this one the home's list differs from it, and a file that took the 700 list is seen."""
    sid = subprocess.run(["whoami", "/user", "/fo", "csv", "/nh"], capture_output=True, text=True, check=True)
    sid = sid.stdout.strip().split(",")[-1].strip('"')
    assert sid.startswith("S-1-"), sid
    subprocess.run(["icacls", str(folder), "/grant", f"*{sid}:(OI)(CI)(F)"], capture_output=True, check=True)


@pytest.fixture
def pb(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("PITBOARD_HOME", str(tmp_path / "pb"))
    return tmp_path / "pb"


class Installed:
    """An installed version Claude Code's list names, and a home holding an earlier release's launcher copy, made
    by the test with no mode asked: only the refresh's own folder and moves are read."""

    def __init__(self, tmp_path, monkeypatch, pb):
        self.pb, self.claude = pb, tmp_path / "home" / ".claude"
        self.ver = self.claude / "plugins" / "cache" / "mk" / "windstorm-pit-board" / V
        shutil.copytree(os.path.join(ROOT, "pitboard"), self.ver / "pitboard", ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copytree(os.path.join(ROOT, "bin"), self.ver / "bin")
        (self.claude / "plugins" / "installed_plugins.json").write_text(json.dumps({"version": 2, "plugins": {
            "windstorm-pit-board@mk": [{"scope": "user", "installPath": str(self.ver), "version": V}]}}))
        pb.mkdir(parents=True, exist_ok=True)
        if os.name == "nt":
            own_entry(pb)
        for d in ("bin", "pitboard", "update", "logs"):
            (pb / d).mkdir(parents=True)
        (pb / "bin" / "pitboard").write_bytes(open(os.path.join(ROOT, "bin", "pitboard"), "rb").read())
        (pb / "pitboard" / "launch.py").write_bytes(
            b"# a launcher from an earlier release\n" + open(os.path.join(ROOT, "pitboard", "launch.py"), "rb").read())
        monkeypatch.delenv("PITBOARD_SELF_UPDATE", raising=False)
        monkeypatch.setattr(SC, "CHECK_SECONDS", 120)       # the check's limit is the test's own, not a loaded machine's
        self.staged = []
        real = SC._answers

        def answers(folder, home):
            """The refresh's own folder, read while its check runs (it is gone after the refresh)."""
            self.staged.append(self.read(folder))
            return real(folder, home)
        monkeypatch.setattr(SC, "_answers", answers)

    def read(self, folder):
        if os.name == "nt":
            return folder, acl(folder), plain_folder(os.path.dirname(folder)), \
                {r: (acl(os.path.join(folder, r)), plain_file(os.path.dirname(os.path.join(folder, r))))
                 for r in (os.path.join("bin", "pitboard"), os.path.join("pitboard", "launch.py"))}
        return folder, stat.S_IMODE(os.stat(folder).st_mode), None, None

    def go(self):
        return SC.refresh(str(self.pb), {"self_update": True}, root=str(self.ver), claude_dir=str(self.claude))


@WINDOWS
def test_G2_1_P329_this_windows_python_says_whether_mode_700_makes_a_protected_list(tmp_path):
    """The probe: not a check of Pit Board's, a reading of this Python's own, said in each Windows job's log."""
    p = tmp_path / "asked-700"
    os.mkdir(p, 0o700)
    protected, sddl = acl(p)
    warnings.warn(f"P329 probe: Python {sys.version.split()[0]} ({sys.version}): os.mkdir(path, 0o700) made "
                  f"{'a PROTECTED' if protected else 'no protected'} access list: {sddl}")


@WINDOWS
def test_G2_1_P329_a_home_made_elevated_on_windows_takes_its_folders_access_list(pb):
    """The home and each folder Pit Board makes in it, first to write into no home at all: no protected list, and
    each the very list a folder made in the same place with no mode asked gets."""
    pb.parent.mkdir(parents=True, exist_ok=True)
    own_entry(pb.parent)
    store.ensure_home()
    store.own_dir(os.path.join(str(pb), "update", "deeper"))
    folders = [pb] + [pb / s for s in ("lanes", "state", "logs", "update", os.path.join("update", "deeper"))]
    seen = {str(f): (acl(f), plain_folder(os.path.dirname(str(f)))) for f in folders}
    wrong = {f: (got, want) for f, (got, want) in seen.items() if got[0] or got[1] != want[1]}
    assert not wrong, wrong


@WINDOWS
def test_G2_1_P329_the_launcher_refresh_on_windows_leaves_files_with_the_homes_own_list(tmp_path, monkeypatch, pb):
    """The refresh's own folder takes the home's list, and so do the launcher's files moved from it into the home."""
    w = Installed(tmp_path, monkeypatch, pb)
    assert w.go() == f"stable launcher before-0.1.2 -> {V}, backup kept"
    assert len(w.staged) == 1
    folder, got, want, files = w.staged[0]
    assert os.path.basename(folder).startswith(".refresh-")
    wrong = {}                                                # each read whole, so a red names every one of them
    if got[0] or got[1] != want[1]:
        wrong["the refresh's own folder"] = (got, want)
    for rel, (fgot, fwant) in files.items():
        if fgot[1] != fwant[1]:
            wrong["staged " + rel] = (fgot, fwant)
    for rel, _ in SC.FILES:                                   # in the home now: each moved in from that folder
        path = pb / rel
        if acl(path)[1] != plain_file(path.parent)[1]:
            wrong["moved into the home: " + rel] = (acl(path), plain_file(path.parent))
    assert not wrong, wrong
    assert not [n for n in os.listdir(pb) if n.startswith(".refresh-")]


@POSIX
def test_G2_1_P329_on_linux_and_macos_the_home_and_the_refreshs_folder_stay_700(tmp_path, monkeypatch, pb):
    old = os.umask(0o002)
    try:
        store.ensure_home()
    finally:
        os.umask(old)
    for f in [pb] + [pb / s for s in ("lanes", "state", "logs")]:
        assert stat.S_IMODE(f.stat().st_mode) == 0o700, (f, oct(f.stat().st_mode))
    shutil.rmtree(pb)
    pb.mkdir()
    w = Installed(tmp_path, monkeypatch, pb)
    assert w.go() == f"stable launcher before-0.1.2 -> {V}, backup kept"
    assert [s[1] for s in w.staged] == [0o700]
    assert stat.S_IMODE((pb / "bin" / "pitboard").stat().st_mode) == 0o755
    assert stat.S_IMODE((pb / "pitboard" / "launch.py").stat().st_mode) == 0o644


def asks_a_mode_on_windows(source):
    """[(line, the call)] of each folder made with a mode asked that Windows reaches: os.mkdir or os.makedirs with a
    mode, and every tempfile.mkdtemp or TemporaryDirectory (each asks for 700). A call passes only on the side of an
    `if` on the system that Windows never takes."""
    tree, out = ast.parse(source), []
    windows = ("os.name == 'nt'", "WINDOWS")

    def walk(node, away):
        if isinstance(node, ast.If):
            asked = ast.get_source_segment(source, node.test).replace('"', "'")
            nt, other = asked in windows, asked in ("os.name != 'nt'", "not WINDOWS")
            walk(node.test, away)
            for n in node.body:
                walk(n, away or other)
            for n in node.orelse:
                walk(n, away or nt)
            return
        if isinstance(node, ast.IfExp):
            asked = ast.get_source_segment(source, node.test).replace('"', "'")
            walk(node.body, away or asked in ("os.name != 'nt'", "not WINDOWS"))
            walk(node.orelse, away or asked in windows)
            return
        if isinstance(node, ast.Call) and not away:
            name = getattr(node.func, "attr", getattr(node.func, "id", ""))
            mode = len(node.args) > 1 or any(k.arg in ("mode", None) for k in node.keywords)
            if (name in ("mkdir", "makedirs") and mode) or name in ("mkdtemp", "TemporaryDirectory"):
                out.append((node.lineno, ast.get_source_segment(source, node)))
        for n in ast.iter_child_nodes(node):
            walk(n, away)
    walk(tree, False)
    return out


def test_G2_1_P329_no_module_asks_windows_for_a_folder_mode():
    """The sweep, by source and on every system: every module Pit Board ships, the alarm's too."""
    for planted, n in (("os.mkdir(p, 0o700)", 1), ("os.makedirs(p, mode=0o700, exist_ok=True)", 1),
                       ("tempfile.mkdtemp()", 1), ("os.makedirs(p, exist_ok=True)", 0),
                       ("if WINDOWS:\n    os.mkdir(p, 0o700)\nelse:\n    os.mkdir(p)", 1),
                       ("if os.name == 'nt':\n    os.mkdir(p)\nelse:\n    os.mkdir(p, 0o700)", 0)):
        assert len(asks_a_mode_on_windows(planted)) == n, planted
    folder, found, read = os.path.join(ROOT, "pitboard"), [], 0
    for at, _, names in os.walk(folder):
        for name in sorted(names):
            if name.endswith(".py"):
                with open(os.path.join(at, name), encoding="utf-8") as f:
                    text = f.read()
                read += 1
                found += [f"{os.path.relpath(os.path.join(at, name), ROOT)}:{n}: {call}"
                          for n, call in asks_a_mode_on_windows(text)]
    assert read >= 15 and found == []


@WINDOWS
def test_G2_1_P329_the_alarms_folder_on_windows_takes_the_list_of_the_folder_it_is_made_in(tmp_path, monkeypatch):
    """Setup from an elevated window, then the alarm's own run as the same person's ordinary one."""
    from pitboard import alarm
    own_entry(tmp_path)
    home = tmp_path / "windstorm"
    monkeypatch.setenv("WINDSTORM_HOME", str(home))
    with alarm.Lock():
        alarm.save(alarm.here("tools", "one.json"), {})
    folders = [home, home / "alarm", home / "alarm" / "tools"]
    seen = {str(f): (acl(f), plain_folder(os.path.dirname(str(f)))) for f in folders}
    wrong = {f: (got, want) for f, (got, want) in seen.items() if got[0] or got[1] != want[1]}
    assert not wrong, wrong


@POSIX
def test_G2_1_P329_on_linux_and_macos_the_alarms_folder_stays_700(tmp_path, monkeypatch):
    from pitboard import alarm
    monkeypatch.setenv("WINDSTORM_HOME", str(tmp_path / "windstorm"))
    old = os.umask(0o002)
    try:
        with alarm.Lock():
            alarm.save(alarm.here("tools", "one.json"), {})
    finally:
        os.umask(old)
    for f in ("alarm", os.path.join("alarm", "tools")):
        assert stat.S_IMODE(os.stat(tmp_path / "windstorm" / f).st_mode) == 0o700, f
