"""The suite's own helper for the links a test makes (conftest.make_link). Where Windows refuses this account a link
(WinError 1314: no Developer Mode, not an administrator, as on an ordinary person's Windows), the test that needs the
link is skipped by name, never passed; every other error is raised as it came."""
import errno
import os

import pytest

import conftest as C


def refused(winerror, code=errno.EPERM, words="refused", raised=None):
    def symlink(to, at, target_is_directory=False):
        e = OSError(code, words, str(to), None, str(at))
        if winerror is not None:
            e.winerror = winerror
        if raised is not None:
            raised.append(e)
        raise e
    return symlink


def test_G20_3_a_link_windows_refuses_this_account_is_a_skip_by_name(tmp_path, monkeypatch):
    monkeypatch.setattr(os, "symlink", refused(1314, words="A required privilege is not held by the client"))
    with pytest.raises(pytest.skip.Exception) as e:
        C.make_link(str(tmp_path / "to"), str(tmp_path / "at"))
    assert C.NO_LINK_HERE in str(e.value) and "WinError 1314" in str(e.value), str(e.value)
    assert not os.path.lexists(str(tmp_path / "at"))


def test_G20_3_a_link_that_windows_makes_and_does_not_follow_is_a_skip_by_name(tmp_path, monkeypatch):
    (tmp_path / "to").write_text("x")

    def symlink(to, at, target_is_directory=False):       # made, as Windows makes it for an account that may: a file
        with open(at, "x"):                               # stands in for it, since this account may make none
            made.append(at)
    made = []

    def stat(path, *a, **k):
        e = OSError(errno.EINVAL, "The path cannot be traversed because it contains an untrusted mount point", str(path))
        e.winerror = 448
        raise e
    with monkeypatch.context() as m, pytest.raises(pytest.skip.Exception) as e:
        m.setattr(os, "symlink", symlink)
        m.setattr(os, "stat", stat)
        C.make_link(str(tmp_path / "to"), str(tmp_path / "at"))
    assert C.LINK_NOT_FOLLOWED in str(e.value) and "WinError 448" in str(e.value), str(e.value)
    assert made == [str(tmp_path / "at")]
    assert not os.path.lexists(str(tmp_path / "at"))


def test_G20_3_a_link_to_nothing_is_made_as_the_test_asks(tmp_path):
    C.make_link(str(tmp_path / "nothing"), str(tmp_path / "at"))
    assert os.path.lexists(str(tmp_path / "at")) and not os.path.exists(str(tmp_path / "at"))


@pytest.mark.parametrize("winerror,code", [(5, errno.EACCES), (3, errno.ENOENT), (None, errno.EEXIST)],
                         ids=["access denied", "a folder on the way not there", "already there, no Windows code"])
def test_G20_3_every_other_error_making_a_link_is_raised_as_it_came(tmp_path, monkeypatch, winerror, code):
    raised = []
    monkeypatch.setattr(os, "symlink", refused(winerror, code, raised=raised))
    with pytest.raises(OSError) as e:
        C.make_link(str(tmp_path / "to"), str(tmp_path / "at"))
    assert e.value is raised[0] and e.value.errno == code and getattr(e.value, "winerror", None) == winerror


def _plain(p):
    """Windows' readlink may give a link's target in its long-path form: \\\\?\\C:\\... or \\\\?\\UNC\\server\\share."""
    if p.startswith("\\\\?\\UNC\\"):
        return "\\\\" + p[8:]
    return p[4:] if p.startswith("\\\\?\\") else p


def test_G20_3_where_a_link_can_be_made_it_is_made(tmp_path):
    (tmp_path / "to").write_text("x")
    C.make_link(str(tmp_path / "to"), str(tmp_path / "at"))           # a skip by name where this account may not
    got = _plain(os.readlink(str(tmp_path / "at")))             # what readlink says, its long-path form taken off
    assert os.path.islink(str(tmp_path / "at")) and got == str(tmp_path / "to"), got
    (tmp_path / "dir").mkdir()
    C.make_link(str(tmp_path / "dir"), str(tmp_path / "dir-at"), target_is_directory=True)
    assert os.path.islink(str(tmp_path / "dir-at")) and os.path.isdir(str(tmp_path / "dir-at"))
