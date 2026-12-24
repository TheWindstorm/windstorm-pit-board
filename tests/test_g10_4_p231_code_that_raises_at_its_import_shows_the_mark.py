"""P231 (G10.4) under P252's ImportError planting, the sh wrapper (statusline.sh): a version
whose code can be read but raises at its import. Pit Board's run ends with the error, so the wrapper prints P231's mark
where the segment stands, the redraw ends 0, and neither stream carries a traceback (the wrapper sends the run's stderr
to /dev/null). The mark is never kept: a second redraw shows it again. Under dash, bash and bash --posix.

The Windows wrapper's case: test_g10_4_p231_on_windows_code_that_raises_at_its_import_shows_the_mark.py. Held in CI
first; seen on a real machine at the Mac sitting and the laptop walk."""
import shutil
import subprocess

import pytest

from capped import again_while_cut
from conftest import NOT_ON_WINDOWS_SH
from pitboard import __version__, setup as S
from test_g10_p54_no_python import SHELLS, _clock, fixture, run, segfile, world  # noqa: F401  (world: the fixture)

MARK = S.NOT_READ


def plant_import_error(home):
    """P252's planting: the installed version's render.py, readable, raises at its import."""
    v = home / ".claude" / "plugins" / "cache" / "thewindstorm" / "windstorm-pit-board" / __version__
    with open(v / "pitboard" / "render.py", "a", encoding="utf-8") as f:
        f.write("\nraise ImportError('planted at the import')\n")


def sh_redraw(w, shell):
    """One redraw of statusline.sh as Claude Code makes it, as test_g10_p54_no_python's redraw, with its exit code and
    both streams."""
    env = {"HOME": str(w["home"]), "PATH": w["shims"], **_clock()}
    sh = [shutil.which(shell[0]) or "/bin/sh", *shell[1:]]
    r = subprocess.run([*sh, str(w["pb"] / "statusline.sh")], input=fixture("name-1.json"), capture_output=True,
                       env=env, timeout=30)
    return r.returncode, r.stdout, r.stderr


@NOT_ON_WINDOWS_SH
@pytest.mark.parametrize("shell", SHELLS, ids=" ".join)
def test_G10_4_P231_statusline_sh_shows_the_mark_when_the_code_raises_at_its_import(world, shell):
    assert run("add", "--lane", "api-server", "--title", "Pick the venue", "--suggested", "yes")[0] == 0
    code, out, err = again_while_cut(lambda: sh_redraw(world, shell), lambda got: b"1 ask" in got[1])
    assert code == 0 and b"1 ask" in out and MARK.encode("ascii") not in out, (out, err)      # the control
    segfile(world).unlink()                                 # the control's kept segment: P54's, not this test's,
    segfile(world).with_name(f"{segfile(world).stem}-last.seg").unlink()     # and its last count: P351's, for a slow run
    plant_import_error(world["home"])
    for n in (1, 2):                                        # never kept: the second redraw runs Pit Board again
        code, out, err = sh_redraw(world, shell)
        assert (code, out) == (0, MARK.encode("ascii")), (n, code, out, err)
        assert b"Traceback" not in out + err and b"ImportError" not in out + err, (n, out, err)
        assert not segfile(world).exists(), n
