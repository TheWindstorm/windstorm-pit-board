"""P256 (G21.4): a session start with no person in it (claude -p, an SDK, a chat gateway) refreshes the launcher copy in
Pit Board's home as a person's start does, and writes nothing else: nothing goes into the agent's context, and no lane
row, lock, activity mark or env line is left (P201). A copy that could not be refreshed there is told to nobody then,
and the next start with a person in it still tells it (P317).

Seen on a Windows 11 laptop: with sessions started by claude -p alone, the copy stayed an earlier release's.
"""
import json
import os
import time

import pytest

from pitboard import hooks as H, stablecopy as SC
from test_g21_4_p23_the_stable_copys_reads import NOT_ROOT, READ_ONLY_RELS, world  # noqa: F401
from test_g21_4_p317_a_file_of_the_copy_that_stays_refused_is_told_once import SAY, Starts, shut
from test_g7_p201_a_session_with_no_person_in_it import (
    GATEWAY, WAYS, Session, _copy_now, _installed_with_an_older_copy, _kept, _refresh_lines, _start)


def _store(tmp):
    """What is in Pit Board's home but its log, the launcher copy with its backups, the compiled code (P86), and the
    version that ran before, kept for the next person's start (P409; a -dev version keeps none)."""
    copy = {rel.replace(os.sep, "/") for rel, _ in SC.FILES} | {SC.MARKER.replace(os.sep, "/")}
    return [p for p in _kept(tmp) if p not in copy and not (p.endswith(".prev") and p[:-5] in copy)
            and not p.startswith("update/generation-shown/compiled") and p != "update/last-seen-version"]


@pytest.mark.parametrize("way", sorted(WAYS))
def test_G21_4_P256_a_start_with_no_person_in_it_refreshes_the_launcher_copy_and_leaves_nothing_else(tmp_path, way):
    ver, before = _installed_with_an_older_copy(tmp_path)
    s = Session(tmp_path, WAYS[way][0], GATEWAY)
    try:
        r = _start(s, ver)
        first = _copy_now(tmp_path)
        again = _start(s, ver)
    finally:
        s.end()
    assert (r.returncode, r.stdout, r.stderr) == (0, "", ""), r             # nothing goes into the agent's context
    assert (again.returncode, again.stdout, again.stderr) == (0, "", ""), again
    want = {rel: (ver / rel).read_bytes() for rel, _ in SC.FILES}
    assert [rel for rel in want if first[rel] != want[rel]] == [], _refresh_lines(tmp_path)
    assert first[SC.MARKER].decode().strip() == ver.name                    # and the copy says whose it is
    prev = tmp_path / "pb" / "pitboard" / "launch.py.prev"
    assert prev.read_bytes() == before[os.path.join("pitboard", "launch.py")]          # the old copy kept, as elsewhere
    lines = _refresh_lines(tmp_path)
    assert len(lines) == 1 and f"stable launcher 0.1.5 -> {ver.name}, backup kept" in lines[0], lines     # once
    assert _store(tmp_path) == [], _store(tmp_path)      # no lane row, no lock, no activity mark, no env line


@pytest.mark.parametrize("off", ["in config.json", "in the environment"])
def test_G21_4_P256_self_update_off_stops_this_refresh_too(tmp_path, off):
    ver, before = _installed_with_an_older_copy(tmp_path)
    s = Session(tmp_path, [], GATEWAY)
    if off == "in config.json":
        (tmp_path / "pb" / "config.json").write_text('{"self_update": false}')
    else:
        s.env["PITBOARD_SELF_UPDATE"] = "0"
    try:
        r = _start(s, ver)
    finally:
        s.end()
    assert (r.returncode, r.stdout) == (0, "") and _refresh_lines(tmp_path) == []
    assert [rel for rel, data in _copy_now(tmp_path).items() if data != before[rel]] == []


def test_G21_4_P256_no_other_hook_of_such_a_session_refreshes_it(tmp_path, monkeypatch):
    monkeypatch.setenv("PITBOARD_HOME", str(tmp_path / "pb"))
    monkeypatch.setattr(H, "no_person_in_it", lambda *a, **k: "print-mode")
    called = []
    monkeypatch.setattr(SC, "refresh", lambda home, cfg, **k: called.append(home))
    for name in H.HANDLERS:
        assert H.handle(name, json.dumps({"session_id": "s1", "source": "startup"})) is None
        assert len(called) == 1, name        # session-start is the first, and the only one


@NOT_ROOT
@pytest.mark.parametrize("rel", READ_ONLY_RELS)
def test_G21_4_P256_a_file_refused_there_is_still_told_at_the_next_start_with_a_person_in_it(
        world, monkeypatch, rel):  # noqa: F811
    start = Starts(world, monkeypatch)
    shut(world, start.pb / rel)
    before = {r: (start.pb / r).read_bytes() for r in READ_ONLY_RELS}
    monkeypatch.setattr(H, "no_person_in_it", lambda *a, **k: "print-mode")
    for _ in range(2):
        assert H.handle("session-start", json.dumps({"session_id": "g1", "source": "startup"})) is None
    assert world.started == []                                              # what cannot be replaced is not tried
    log = (start.pb / "logs" / "pitboard.log").read_text(encoding="utf-8")
    assert log.count("left the copy as it was") == 2 and log.count("cannot be replaced; the next session") == 2, log
    assert [r for r in READ_ONLY_RELS if (start.pb / r).read_bytes() != before[r]] == []
    monkeypatch.setattr(H, "no_person_in_it", lambda *a, **k: None)
    told, logged, ran, text = start()
    assert len(told) == 1 and SAY in told[0] and ran, text                  # nobody was told before: told now
    told, logged, ran, text = start()
    assert (told, logged, ran) == ([], [], False), (told, logged)           # and once


def test_G21_4_P256_a_file_a_program_holds_there_is_tried_again_and_told_to_a_person_when_it_stays(
        world, monkeypatch):  # noqa: F811
    start, real = Starts(world, monkeypatch), os.replace
    leave, shown = str(start.pb / "pitboard" / "leave.py"), start.pb / "update" / "generation-shown"

    def replace(src, dst, *a, **k):
        if str(dst) == leave:
            raise PermissionError(13, "in use (a stand-in for a file another program holds open)", str(dst))
        return real(src, dst, *a, **k)
    monkeypatch.setattr(os, "replace", replace)
    monkeypatch.setattr(H, "no_person_in_it", lambda *a, **k: "print-mode")
    for _ in range(2):                                                      # the second one ten minutes later
        assert H.handle("session-start", json.dumps({"session_id": "g1", "source": "startup"})) is None
        for n in os.listdir(shown):
            os.utime(shown / n, (time.time() - 3600,) * 2)
    assert len(world.started) == 2
    monkeypatch.setattr(H, "no_person_in_it", lambda *a, **k: None)
    told, logged, ran, text = start()
    assert len(told) == 1 and "leave.py" in told[0] and SAY in told[0], text
