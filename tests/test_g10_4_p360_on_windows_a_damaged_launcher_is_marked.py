"""P360 (G10.4, due 0.1.7), the Windows wrapper (statusline.py, pitboard/winline.py), which starts launch.py itself: a
launch.py that is damaged and still ends 0 (empty, cut, or Python that does nothing) shows the mark, never silence.
Run in each shell Claude Code may run the setting in, and by the wrapper's own code on every system. The sh wrapper's
cases, and why: test_g10_4_p360_a_damaged_launcher_is_never_read_as_nothing_waits.py."""
import os
import time

import pytest

from pitboard import setup as S, winline as W
from test_g10_5_p191_the_status_line_on_windows import OWN_BASH, SHELLS, installed, redraw, sample, world  # noqa: F401
from test_g21_4_p129_a_damaged_copy_of_pit_boards_code_in_its_home_is_said import LAUNCHER_WAYS, damage

OLD_ENDS = ["    sys.exit(main())", "    sys.exit(end_with(main()))"]            # launch.py's last line, 0.1.0 to 0.1.6


def uncut(call):
    """One redraw that the wrapper's 1 s cap did not cut: a cut one shows the same mark on a busy computer, so it proves
    nothing here and is made again."""
    for _ in range(12):
        t = time.monotonic()
        out = call()
        if time.monotonic() - t < S.STATUS_CAP_SECONDS:
            return out
    pytest.fail("every redraw was cut at the cap: a busy computer, nothing read")


@pytest.mark.parametrize("kind,shell", SHELLS, ids=[k for k, _ in SHELLS])
@pytest.mark.parametrize("how", LAUNCHER_WAYS)
def test_G10_4_P360_on_windows_a_damaged_launcher_shows_the_mark_and_never_silence(installed, kind, shell, how):
    launch = installed["pb"] / "pitboard" / "launch.py"
    whole = launch.read_bytes()
    assert uncut(lambda: redraw(installed, shell, sample(), OWN_BASH))[1] == "mine"
    [f.unlink() for f in (installed["pb"] / "state").glob("*.seg")]
    damage(launch, how)
    code, out, err = uncut(lambda: redraw(installed, shell, sample(), OWN_BASH))
    assert (code, out) == (0, S.NOT_READ + " · mine"), (how, out, err)
    assert not list((installed["pb"] / "state").glob("*.seg"))
    launch.write_bytes(whole)
    assert uncut(lambda: redraw(installed, shell, sample(), OWN_BASH))[1] == "mine"


def test_G10_4_P360_on_windows_the_launchers_of_every_version_are_known_as_whole(tmp_path):
    launch = tmp_path / "pitboard" / "launch.py"
    launch.parent.mkdir()
    with open(os.path.join(os.path.dirname(os.path.abspath(W.__file__)), "launch.py"), "rb") as f:
        now = f.read()
    launch.write_bytes(now)
    assert W.whole(str(tmp_path))
    for last in OLD_ENDS:
        launch.write_bytes(b"import sys\nif __name__ == '__main__':\n" + last.encode() + b"\n")
        assert W.whole(str(tmp_path)), last
    for n in range(0, len(now) - 400, 997):                         # cut anywhere: never whole
        launch.write_bytes(now[:n])
        assert not W.whole(str(tmp_path)), n
    launch.unlink()
    assert not W.whole(str(tmp_path))
