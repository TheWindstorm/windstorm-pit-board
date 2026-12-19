"""P325 (G18.3, FALSE): uninstall never says Pit Board is already off this computer when its home could not be read.

Read 2026-12-18 in release 0.1.6's head (9cce4bc): where no version runs and Claude Code's plugin list has no Pit Board,
`uninstall --apply` asks whether Pit Board's home is there with os.path.lexists, which says false, with no error, when
the home cannot be read (on Windows, a folder above it that is a junction Windows will not go through, error 448). It
then said "Pit Board is already off this computer" and that the home folder is not there, and ended 0.

The stand-in, on every system: os.lstat and os.listdir of the home raise OSError 22 with Windows error 448, as the
Windows 11 seat's did through such a junction. The control: a home that is really gone keeps P263's words and exit 0.
"""
import json
import os
import sys

import pytest

from pitboard import launch, leave as L
from test_g21_p184_windows_lines_name_python import _nt

UNTRUSTED = "The path cannot be traversed because it contains an untrusted mount point"
OFF = "Pit Board is already off this computer"


@pytest.fixture
def off_world(tmp_path, monkeypatch):
    """Claude Code's plugin list read, with no Pit Board in it (Claude Code's own uninstall ran), and Pit Board's home."""
    user, home = tmp_path / "user", tmp_path / "pb"
    (user / ".claude" / "plugins").mkdir(parents=True)          # the launcher reads ~/.claude, as Claude Code's own
    (user / ".claude" / "plugins" / "installed_plugins.json").write_text(json.dumps({"version": 2, "plugins": {}}))
    for name in ("HOME", "USERPROFILE"):                         # ~ on every system, and as Windows spells it
        monkeypatch.setenv(name, str(user))
    monkeypatch.setenv("PITBOARD_HOME", str(home))
    return home


def refuse(monkeypatch, home):
    top = os.path.abspath(str(home))

    def refused(real_f):
        def f(p, *a, **k):
            q = os.path.abspath(os.fspath(p)) if isinstance(p, (str, bytes, os.PathLike)) else None
            if q is not None and (q == top or q.startswith(top + os.sep)):
                e = OSError(22, UNTRUSTED, q, 448)
                if getattr(e, "winerror", None) is None:      # off Windows OSError keeps no Windows error: given
                    e.winerror = 448
                raise e
            return real_f(p, *a, **k)
        return f
    for name in ("lstat", "stat", "listdir", "scandir"):
        monkeypatch.setattr(os, name, refused(getattr(os, name)))


def run(argv, capsys):
    code = L.nowhere(launch, argv, None, False)
    out = capsys.readouterr()
    return code, out.out, out.err


@pytest.mark.parametrize("argv", [["uninstall", "--apply"], ["uninstall"]], ids=["apply", "plan"])
def test_G18_3_P325_a_home_that_could_not_be_read_is_never_said_off_or_not_there(off_world, monkeypatch, capsys,
                                                                                 argv):
    (off_world / "lanes").mkdir(parents=True)
    refuse(monkeypatch, off_world)
    code, out, err = run(argv, capsys)
    assert code == 1, (out, err)
    assert OFF not in out + err and "is not there" not in out + err, (out, err)
    assert "Pit Board was removed" not in out + err, (out, err)                # never said as gone either
    assert err.endswith("once it opens, run the same uninstall command again.\n"), err   # the last thing before exit 1


@pytest.mark.parametrize("system", ["windows", "elsewhere"])
def test_G18_3_P325_the_step_line_is_said_whole(off_world, monkeypatch, capsys, system):
    (off_world / "lanes").mkdir(parents=True)
    refuse(monkeypatch, off_world)
    home = os.path.abspath(str(off_world))
    if system == "windows":
        with _nt(monkeypatch):
            code, out, err = run(["uninstall", "--apply"], capsys)
        want = (f"Nothing was removed. {home} could not be read (Windows error 448). Next: open that folder in File "
                f'Explorer, or run dir "{home}"; once it opens, run the same uninstall command again.\n')
    else:
        if sys.platform == "win32":
            pytest.skip("the form off Windows: Windows' own leg runs the Windows form")
        code, out, err = run(["uninstall", "--apply"], capsys)
        want = (f"Nothing was removed. {home} could not be read (Windows error 448). Next: open that folder, or run "
                f'ls "{home}"; once it opens, run the same uninstall command again.\n')
    assert code == 1 and out == "" and err == want, (out, err)


def test_G18_3_P325_a_home_that_is_really_gone_is_still_said_off(off_world, capsys):
    """The control (P263): no home at all, so Pit Board is off and the home is not there, exit 0."""
    code, out, err = run(["uninstall", "--apply"], capsys)
    assert code == 0 and out.startswith(OFF) and "is not there" in out and err == "", (out, err)
