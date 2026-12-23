"""P313 (G7.2): whether a lane's log can be read is answered by opening it for reading, never by os.access.

Seen 2026-12-17 on Windows (the suite's own P82 test, with reading of a lane's log denied by an access-list entry):
"no A4" typed in gamma's session printed 'An open A4 waits in: "Beta" (key beta).' for beta, whose log could not be
read. Pit Board asked os.access whether the log could be read. On Windows os.access does not read an access list, so
the lane passed as read and was answered from its cache. The same guard stood before the list of every lane, the
page, and version's count of lanes not read. A lane not read was taken as read: the person cannot tell which.
"""
import os

import pytest

from conftest import IS_ROOT, unreadable
from test_g6_2_p64_version_says_what_is_there import FOLDER_LOOK_PASSES_ON_WINDOWS
from test_g7_2_p82_ok_in_another_lane import home, run, typed  # noqa: F401  (home: the three lanes, autouse)

from pitboard import cli, page, store

NOT_READ = "No other lane on this machine that could be read holds an open A4 (1 could not be read).\n"


def four_roads(faults, why):
    """Each road that reads another lane, with beta's log unreadable: each names it as not read."""
    said = typed("gamma", "no A4")
    if NOT_READ not in said or "waits in" in said:
        faults.append(f"{why}: no A4 in gamma:\n{said}")
    code, out, err = run("list", "--all-lanes")
    if "1 lane could not be read: beta" not in out + err or "Beta question" in out:
        faults.append(f"{why}: list --all-lanes: {code}\n{out}{err}")
    names, asks, unread, _ = page.collect(store.config())
    if unread != ["beta"] or any("Beta question" in a.get("title", "") for a in asks):
        faults.append(f"{why}: the page: unread {unread}, {len(asks)} asks")
    lines = cli._unread_lines(store.home())
    if not any(ln.startswith("1 lane's log could not be read") for ln in lines):
        faults.append(f"{why}: version: {lines}")


@pytest.mark.skipif(IS_ROOT, reason="root reads whatever the mode")
def test_G7_2_P313_a_lane_whose_log_cannot_be_opened_is_never_answered_from_its_cache(home):
    """On every system, with the log made unreadable (mode 000; on Windows a deny on reading its data); proven made
    before it counts. The cache is fresh, as when the road answered from it."""
    store.peek_state("beta", store.config())
    faults = []
    give_back = unreadable(store.log_path("beta"))
    try:
        try:
            with open(store.log_path("beta"), "rb"):
                pass
            pytest.fail("the world was not made: beta's log opens")
        except PermissionError:
            pass
        four_roads(faults, "unreadable")
    finally:
        give_back()
    assert not faults, f"{len(faults)} fault(s):\n" + "\n".join(faults)


@pytest.mark.skipif(IS_ROOT, reason="root reads whatever the mode")
def test_G7_2_P313_os_access_saying_yes_is_never_taken_as_a_read(home, monkeypatch):
    """What Windows' os.access does with a denied read, on every system: it says yes. The answer comes from the open."""
    store.peek_state("beta", store.config())
    faults = []
    give_back = unreadable(store.log_path("beta"))
    monkeypatch.setattr(os, "access", lambda *a, **kw: True)
    try:
        four_roads(faults, "os.access says yes")
    finally:
        give_back()
    assert not faults, f"{len(faults)} fault(s):\n" + "\n".join(faults)


@pytest.mark.skipif(IS_ROOT, reason="root reads whatever the mode")
@pytest.mark.skipif(os.name == "nt", reason=FOLDER_LOOK_PASSES_ON_WINDOWS)
def test_G7_2_P313_the_step_for_a_home_that_cannot_be_read_comes_from_a_read(tmp_path, monkeypatch):
    """The setup record's step (P283), chosen by whether a home can be read. os.access says yes, as Windows' does
    with a denied read; the step comes from the read itself. Not on Windows: the folder is not shut there for an
    account with the backup privilege (FOLDER_LOOK_PASSES_ON_WINDOWS), so on Windows this half is read in code."""
    from pitboard import leave
    folder = tmp_path / "other-pb"
    folder.mkdir()
    (folder / "setup-record.json").write_text("{}\n")
    back = unreadable(folder)
    monkeypatch.setattr(os, "access", lambda *a, **kw: True)
    try:
        try:
            os.listdir(folder)
            pytest.fail("the world was not made: the folder can be listed")
        except PermissionError:
            pass
        step = leave.record_step(str(folder))
    finally:
        back()
    assert step.startswith("Make ") and "readable by this user" in step, step


@pytest.mark.skipif(IS_ROOT, reason="root reads whatever the mode")
def test_G7_2_P313_the_step_for_a_wrapper_that_cannot_be_read_comes_from_a_read(tmp_path, monkeypatch):
    """The wrapper's step (P128), chosen by whether the wrapper can be read. os.access says yes, as Windows' does
    with a denied read; the step comes from the read itself. On every system: a file's read deny holds on Windows."""
    from pitboard import leave
    wrapper = tmp_path / "statusline.sh"
    wrapper.write_text("printf mine\n")
    back = unreadable(wrapper)
    monkeypatch.setattr(os, "access", lambda *a, **kw: True)
    try:
        try:
            open(wrapper, "rb").close()
            pytest.fail("the world was not made: the wrapper opens")
        except PermissionError:
            pass
        holds, then = leave.wrapper_stop(str(wrapper), "the wrapper could not be read (PermissionError)")
    finally:
        back()
    assert holds.endswith(leave.IF_ONE) and then.startswith(leave.or_held("Let your account read that file")), (holds, then)
