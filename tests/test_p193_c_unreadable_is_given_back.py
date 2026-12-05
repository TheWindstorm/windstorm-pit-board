"""P193 (C): a file a test makes unreadable, to hold the third answer ("could not be read") on every system, is given
back at that test's end even when the test fails, so the run's temp folder can be cleared and the next test never
meets it. Two tests in this order: the first fails on purpose with its file unreadable, the second reads that file and
removes its folder. The second fails unless the first ran first in the same session and saw its file unreadable,
so it never passes alone."""
import shutil

import pytest

from conftest import IS_ROOT, unreadable

_LEFT = {}


@pytest.mark.xfail(raises=AssertionError, strict=True, reason="fails on purpose, with a file it made unreadable")
def test_P193_C_a_test_that_fails_with_a_file_it_made_unreadable(tmp_path_factory):
    folder = tmp_path_factory.mktemp("left")
    f = folder / "unread.txt"
    f.write_text("x", encoding="utf-8")
    unreadable(f)
    if not IS_ROOT:                                          # root reads a file of mode 000
        with pytest.raises(PermissionError):
            f.read_text(encoding="utf-8")
    _LEFT["folder"] = folder                                 # the mark: made, and seen unreadable, in this session
    assert False, "on purpose: this test fails with its file still unreadable"


def test_P193_C_after_it_the_file_reads_again_and_its_folder_can_be_removed():
    folder = _LEFT.get("folder")                             # alone (-k, a rerun, another order) this proves nothing
    assert folder is not None, ("the failing test above did not run first in this session, or did not see its file "
                                "unreadable: run the two together")
    assert (folder / "unread.txt").read_text(encoding="utf-8") == "x"
    shutil.rmtree(folder)
    assert not folder.exists()
