"""P231 (G10.4) under P252's ImportError planting, the Windows wrapper (statusline.py,
pitboard/winline.py): a version whose code can be read but raises at its import. Pit Board's run ends with the error, so
the wrapper prints P231's mark where the segment stands, the redraw ends 0, and neither stream carries a traceback
(winline sends the run's stderr to DEVNULL). The mark is never kept: a second redraw shows it again. Under Git Bash and
Windows PowerShell on Windows; bash elsewhere, where the wrapper's own code is the same.

The sh wrapper's case: test_g10_4_p231_code_that_raises_at_its_import_shows_the_mark.py."""
import pytest

from capped import again_while_cut
from pitboard import setup as S
from test_g10_4_p231_code_that_raises_at_its_import_shows_the_mark import plant_import_error
from test_g10_5_p191_the_status_line_on_windows import (OWN_BASH, SHELLS, SID, installed, redraw, run,  # noqa: F401
                                                        sample, world)

MARK = S.NOT_READ


@pytest.mark.parametrize("kind,shell", SHELLS, ids=[k for k, _ in SHELLS])
def test_G10_4_P231_the_windows_wrapper_shows_the_mark_when_the_code_raises_at_its_import(installed, kind, shell):
    assert run("add", "--lane", "api-server", "--title", "Pick the venue", "--suggested", "yes")[0] == 0
    code, out, err = again_while_cut(lambda: redraw(installed, shell, sample(), OWN_BASH),
                                     lambda got: "1 ask" in got[1])
    assert code == 0 and "1 ask" in out and out.endswith(" · mine") and MARK not in out, (out, err)   # the control
    (installed["pb"] / "state" / f"{SID}.seg").unlink()    # the control's kept segment: P54's, not this test's,
    (installed["pb"] / "state" / f"{SID}-last.seg").unlink()       # and its last count: P351's, for a slow run
    plant_import_error(installed["home"])
    for n in (1, 2):
        code, out, err = redraw(installed, shell, sample(), OWN_BASH)
        assert (code, out) == (0, MARK + " · mine"), (n, code, out, err)
        assert "Traceback" not in out + err and "ImportError" not in out + err, (n, out, err)
        assert not (installed["pb"] / "state" / f"{SID}.seg").exists(), n
