"""P186 (issue 253) and P187 (issue 254), G18.1: on a disk that matches names in any case, setup --folder knows the
home folder, and the folder its sessions run in, however the folder's name is written.

Seen 2026-12-04 on a test account on a Mac of ours (APFS, case-blind; Apple's Python 3.9.6), in plan mode:
- P186: setup --folder given the home folder in capitals did not see that it was the home folder and planned a
  local-scope setup there, which would reach every session started from the home folder (FALSE, the P6 guard open).
- P187: with two sessions running in ~/Work, setup --folder ~/work counted none and planned the setup (FALSE).
realpath keeps the case it is given; the system gives a session's folder, and getcwd gives ".", in the disk's case.

The cure: where two names differ, the disk in the folder itself is asked whether they are one folder (os.path.samefile),
never the name of the system. Each test's expectation comes from a probe in its own folder: on a case-blind disk the
refusal; on a disk that tells case apart the folder typed in another case is not there, and that is said.
"""
import os

import pytest

from pitboard import folder as F


def case_blind(where):
    """The test's own probe, in its own folder: a name made there, looked for in another case."""
    probe = where / "Case-Probe"
    probe.mkdir()
    try:
        return (where / "CASE-PROBE").exists()
    finally:
        probe.rmdir()


def test_G18_1_P186_issue_253_setup_folder_refuses_the_home_folder_however_its_name_is_written(tmp_path, monkeypatch):
    home = tmp_path / "Home"
    (home / ".claude").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.delenv("PITBOARD_HOME", raising=False)
    typed = tmp_path / "HOME"                               # the home folder, its name in capitals
    if case_blind(tmp_path):
        with pytest.raises(F.Refused, match="is the home folder"):
            F.check(str(typed), sessions=[])
    else:
        with pytest.raises(F.Refused, match="no such folder"):
            F.check(str(typed), sessions=[])
    with pytest.raises(F.Refused, match="is the home folder"):   # as the disk spells it: refused everywhere, as before
        F.check(str(home), sessions=[])


def test_G18_1_P187_issue_254_setup_folder_counts_the_sessions_in_the_folder_however_its_name_is_written(tmp_path):
    lane = tmp_path / "Work"
    lane.mkdir()
    typed = tmp_path / "work"                               # the folder, its name in another case
    ps = ["  101 claude --name one", "  102 claude --name two"]
    by_system = {101: os.path.realpath(lane), 102: os.path.realpath(lane)}   # the system says the disk's case
    found = F.sessions_in(str(typed), ps_lines=ps, cwd_of=by_system.get)
    if case_blind(tmp_path):
        assert found == [101, 102]
        with pytest.raises(F.Refused, match="2 Claude Code sessions"):
            F.check(str(typed), sessions=found)
    else:
        assert found == []
        with pytest.raises(F.Refused, match="no such folder"):
            F.check(str(typed), sessions=found)
    assert F.sessions_in(str(lane), ps_lines=ps, cwd_of=by_system.get) == [101, 102]   # as the disk spells it


def test_G18_1_P186_one_folder_is_known_only_by_the_disk(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    a.mkdir()
    b.mkdir()
    assert F.same_folder(str(a), str(a))
    assert not F.same_folder(str(a), str(b))                        # two folders
    assert not F.same_folder(str(a), str(tmp_path / "gone"))        # one not there: never one folder
    assert F.same_folder("/no/such/place", "/no/such/place")        # the same name is the same, there or not



def denied(a, b):
    raise PermissionError(13, "Permission denied", a)


def test_G18_1_P186_a_home_folder_guard_that_could_not_be_read_refuses_and_is_never_passed(tmp_path, monkeypatch):
    """"Could not be read" is never "not the same folder" (ruled 12-05): the home-folder guard refuses."""
    home = tmp_path / "home"
    (home / ".claude").mkdir(parents=True)
    lane = tmp_path / "lane"
    lane.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.delenv("PITBOARD_HOME", raising=False)
    monkeypatch.setattr(F.os.path, "samefile", denied)
    with pytest.raises(F.Refused) as e:
        F.check(str(lane), sessions=[])
    assert "could not tell whether" in str(e.value) and "is the home folder" in str(e.value)
    assert "PermissionError" in str(e.value) and "Nothing changed." in str(e.value)


def test_G18_1_P187_a_session_whose_folder_could_not_be_read_is_not_counted_as_elsewhere(tmp_path, monkeypatch):
    """"Could not be read" is never "not the same folder" (ruled 12-05): the count stops, never under-counts."""
    lane = tmp_path / "lane"
    lane.mkdir()
    ps = ["  101 claude --name one"]
    monkeypatch.setattr(F.os.path, "samefile", denied)
    with pytest.raises(F.Uncounted, match="process 101 could not be compared with this one .PermissionError."):
        F.sessions_in(str(lane), ps_lines=ps, cwd_of=lambda pid: str(tmp_path / "elsewhere"))
    monkeypatch.setattr(F.os.path, "samefile", lambda a, b: (_ for _ in ()).throw(FileNotFoundError(2, "gone", a)))
    assert F.sessions_in(str(lane), ps_lines=ps, cwd_of=lambda pid: str(tmp_path / "ended")) == []  # gone: elsewhere
