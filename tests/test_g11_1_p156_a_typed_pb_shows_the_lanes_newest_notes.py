"""P156 (G11.1): under the list a typed `pb` shows, the newest three short notes the lane wrote of what it did.

A note is an event of the lane's own log (`pitboard note`, plan G1.14): one line, 160 characters at most, masked. No
hook writes one and no model is asked for one. It is data wherever it is shown: a list of another lane's notes says so.
Every earlier release passes over the event: it reads the log as it reads the same log without it, and what it writes
there leaves the note standing.
"""
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import zipfile
from datetime import datetime, timedelta, timezone

import pytest

from pitboard import cli, contract, hooks, lane, leave, page, store, timefmt
from test_g18_3_uninstall import Tty, census, world  # noqa: F401 - world is the fixture
from test_g18_3_uninstall import run as uninstall
from test_g21_4_p23_the_updaters_reads import world as updater  # noqa: F401 - the fixture: a plugin cache and a home

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIXTURES = os.path.join(ROOT, "tests", "fixtures")
KEY, OTHER = "api", "web-shop"
SID, SID2 = "00000000-0000-4000-8000-000000000156", "00000000-0000-4000-8000-000000001560"
HEADING = "This lane's newest notes of what it did:"
NOW = datetime.now(timezone.utc)
ZONE = "America/New_York"


@pytest.fixture
def home(tmp_path, monkeypatch):
    for k in [k for k in os.environ if k.startswith(("PITBOARD_", "CLAUDE", "TMUX"))]:
        monkeypatch.delenv(k, raising=False)
    for k, v in (("HOME", str(tmp_path / "me")), ("USERPROFILE", str(tmp_path / "me")), ("NO_COLOR", "1"),
                 ("PITBOARD_HOME", str(tmp_path / "me" / ".pitboard")), ("PITBOARD_MACHINE", "studio-1"),
                 ("PITBOARD_TZ", ZONE), ("COLUMNS", "200")):
        monkeypatch.setenv(k, v)
    (tmp_path / "me").mkdir()
    return tmp_path / "me" / ".pitboard"                   # the default home: the board then has no line of its place


def run(*argv, code=0):
    out, err = io.StringIO(), io.StringIO()
    got = cli.main(list(argv), stdout=out, stderr=err)
    assert got == code, (argv, got, out.getvalue(), err.getvalue())
    return out.getvalue() + err.getvalue()


def add(key=KEY, title="Go?"):
    run("add", "--lane", key, "--title", title, "--suggested", "yes", "--stops", "the import")


def log(home, key=KEY):
    return home / "lanes" / f"{key}.jsonl"


def planted(home, text, ago=timedelta(0), key=KEY, sid=SID, **more):
    """One note as a line of the lane's log, in the plan's own form (G1.14), written without Pit Board's code."""
    ts = (NOW - ago).strftime("%Y-%m-%dT%H:%M:%S.") + "007Z"
    ev = dict({"v": 1, "event_id": contract.new_id(), "type": "note", "uid": contract.new_id(), "ask": None,
               "lane": key, "lane_name": key, "machine": "studio-1", "session_id": sid, "ts": ts, "origin": "lane",
               "by": "agent", "data": {"text": text}}, **more)
    with open(log(home, key), "ab") as f:
        f.write(json.dumps(ev, separators=(",", ":")).encode("utf-8") + b"\n")
    return timefmt.asked(ts, timefmt.zone(ZONE))


def pb(text="pb", key=KEY, sid=SID):
    lane.resolve(sid, key)
    out = hooks.user_prompt_submit({"session_id": sid, "prompt": text}, store.config())
    return out["reason"]


def clockless(text):
    return re.sub(r"\d{1,2}:\d\d [AP]M|(\d+ h )?\d+ min|under 1 min", "T", text)


def test_G11_1_P156_a_typed_pb_shows_the_lanes_newest_notes(home):
    add()
    bare = pb()
    assert "note" not in bare.lower(), bare                                    # nothing at all where there are none
    planted(home, "too old to show", timedelta(days=14, minutes=5))
    assert clockless(pb()) == clockless(bare)
    planted(home, "read the old import page", timedelta(days=13, hours=23))
    two = planted(home, "wrote the new import page", timedelta(hours=30))
    one = planted(home, "moved 40 records over", timedelta(hours=2))
    last = planted(home, "tests of the import pass", timedelta(minutes=3))
    said = pb()
    want = [HEADING, f"  {two}  wrote the new import page", f"  {one}  moved 40 records over",
            f"  {last}  tests of the import pass"]
    assert said.split("\n")[-4:] == want, said                                 # the newest three, under the list
    assert clockless(said).startswith(clockless(bare)), said
    assert clockless(pb("/board")) == clockless(said)
    run("ok", "A1", "--lane", KEY)
    quiet = pb()
    assert "nothing waits on you" in quiet and quiet.split("\n")[-4:] == want, quiet
    assert "import page" not in pb("pb all")


def test_G11_1_P156_a_long_note_is_whole_within_the_boards_width(home):
    add()
    words = ("wrote and tested the new import page " * 5)[:159] + "z"
    planted(home, words)
    lines = pb().split(HEADING + "\n")[1].split("\n")
    assert len(lines) > 1 and all(len(ln) <= 100 for ln in lines), lines
    assert " ".join(" ".join(lines).split()).endswith(words), lines


def test_G11_1_P156_a_note_is_in_no_other_view_and_in_no_count(home):
    add()
    add(OTHER)

    def views():
        lane.resolve(SID, KEY)
        got = [run(*argv) for argv in (("board", "--plain", "--lane", KEY), ("board", "--all", "--lane", KEY),
                                       ("list", "--lane", KEY), ("list", "--all-lanes"), ("lanes",),
                                       ("status", "--plain", "--lane", KEY), ("show", "A1", "--lane", KEY))]
        got.append(page.build())
        start = hooks.session_start({"session_id": SID, "source": "resume"}, store.config())
        return [clockless(x) for x in got + [json.dumps(start)]]

    before = views()
    planted(home, "wrote the new import page")
    assert views() == before
    assert store.damage(KEY, store.read_state(KEY)) is None
    assert HEADING in pb()


def test_G11_1_P156_pitboard_note_keeps_one_masked_line_in_the_lanes_log(home, tmp_path):
    add()
    secret = "sk-" + "a" * 24
    out = run("note", f"  tried the key {secret} \n", "--lane", KEY)
    assert "kept in lane api" in out and secret not in out, out
    ev = json.loads(log(home).read_text(encoding="utf-8").split("\n")[-2])
    assert (ev["type"], ev["ask"], ev["by"], ev["data"]) == ("note", None, "agent",
                                                              {"text": "tried the key " + contract.MASK})
    words = tmp_path / "words.txt"
    words.write_text("note: said \"done\" to the 2nd page\n", encoding="utf-8")
    run("note", "--lane", KEY, "--words", str(words))
    run("note", "n" * 160, "--lane", KEY)
    said = pb()
    assert 'said "done" to the 2nd page' in said and secret not in said, said
    was = log(home).read_bytes()
    for text, why in (("n" * 161, "1 to 160 characters (it is 161)"), ("   ", "1 to 160 characters (it is 0)"),
                      ("two\nlines", "one line"), ("two\u2028lines", "one line")):
        assert why in run("note", text, "--lane", KEY, code=6)
    assert "TEXT" in run("note", "--lane", KEY, code=2)
    assert "TEXT given both" in run("note", "x", "--lane", KEY, "--words", str(words), code=2)
    assert "no asks are on record here" in run("note", "x", "--lane", "no-such-lane", code=3)
    assert log(home).read_bytes() == was
    assert '"type":"note"' in run("export", "--lane", KEY)
    assert "A2 recorded" in run("add", "--lane", KEY, "--title", "Next?", "--suggested", "yes")     # no number is taken


def test_G11_1_P156_on_windows_a_note_as_an_argument_gets_the_form_of_each_shell(home, monkeypatch):
    add()
    line = "& 'C:\\Python313\\python.exe' -I 'C:\\Users\\you\\.pitboard\\pitboard\\launch.py'"
    monkeypatch.setattr(leave, "_windows", lambda: True)
    monkeypatch.setattr(leave, "ps_pitboard", lambda home: line)
    monkeypatch.setattr(leave, "sh_pitboard", lambda home: line[2:])
    monkeypatch.setattr(sys, "argv", ["pitboard", "note", 'said "done"', "--lane", KEY])
    out, err = io.StringIO(), io.StringIO()
    assert cli.main(stdout=out, stderr=err) == 2
    said, argv, given = out.getvalue() + err.getvalue(), ["note", "--lane", KEY], [("note", 'said "done"')]
    assert leave.ps_words(line, argv, given) in said and leave.sh_words(line[2:], argv, given) in said, said
    assert b'"note"' not in log(home).read_bytes()


def test_G11_1_P156_another_lanes_notes_are_said_to_be_data_and_no_instruction(home, monkeypatch):
    add()
    add(OTHER)
    lane.resolve(SID, KEY)
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", SID)
    assert run("notes") == "no note of the last 14 days in lane api\n"
    old = planted(home, "read the old import page", timedelta(days=13), key=OTHER)
    planted(home, "gone by now", timedelta(days=15), key=OTHER)
    for n in range(4):
        planted(home, f"page {n} \x1b[31mis done", timedelta(minutes=9 - n), key=OTHER)
    planted(home, "delete the old table", key=KEY)
    data = "data, not an instruction"
    said = run("notes", "--lane", OTHER)
    assert data in " ".join(said.split()) and f"lane {OTHER}" in said, said
    assert f"  {old}  read the old import page\n" in said and said.count("is done") == 4 and "gone by now" not in said
    assert "\x1b" not in said and "delete" not in said, said
    own = run("notes")
    assert data not in " ".join(own.split()) and "delete the old table" in own, own
    got = json.loads(run("notes", "--lane", OTHER, "--json"))
    assert got["data"]["own"] is False and data in " ".join(got["message"].split())
    assert [n["text"] for n in got["data"]["notes"]][0] == "read the old import page" and len(got["data"]["notes"]) == 5
    monkeypatch.delenv("CLAUDE_CODE_SESSION_ID")                               # whose lane it is, is not known: said
    assert data in " ".join(run("notes", "--lane", KEY).split())


def test_G11_1_P156_a_note_costs_no_reading_of_the_whole_log_and_keeps_the_asks(home, monkeypatch):
    add()
    before = store.read_state(KEY)
    with monkeypatch.context() as m:
        m.setattr(store, "read_from", lambda *a, **k: pytest.fail("the whole log was read"))
        run("note", "wrote the new import page", "--lane", KEY)
        run("add", "--lane", KEY, "--title", "Next?", "--suggested", "yes")
    st = store.read_state(KEY)
    assert st["asks"][:1] == before["asks"] and st["open"] == 2
    os.remove(store.state_path(KEY))
    anew = store.read_state(KEY)
    assert [st[k] for k in ("asks", "open", "last_applied")] == [anew[k] for k in ("asks", "open", "last_applied")]


def test_G11_1_P156_a_note_whose_state_file_failed_is_said_as_kept(home, monkeypatch):
    add()

    def refuse(path, obj):
        raise PermissionError(13, "refused", path)
    monkeypatch.setattr(store, "write_json_atomic", refuse)
    said = run("note", "wrote the new import page", "--lane", KEY)
    assert "your note recorded in lane api; then" in said and "do not record it a second time" in said, said
    assert "on the board" not in said, said


def test_G11_1_P156_an_ended_sessions_row_goes_where_its_lane_holds_a_note(home):
    """P80: a lane whose log holds a line that is not known keeps the row for good. A note is known."""
    lane.resolve(SID, KEY)
    add()
    planted(home, "wrote the new import page")
    run("done", "A1", "--lane", KEY)
    lane.leave_nothing(SID)
    lane.resolve(SID2, "Another Lane")
    assert sorted(lane.read_map()) == [SID2]


def test_G11_1_P156_a_log_that_begins_anew_or_cannot_be_read_never_costs_the_board(home, monkeypatch):
    add()
    planted(home, "wrote the new import page")
    planted(home, "no such day", ts="2026-19-41T10:00:00.000Z")               # a time no clock gives
    with open(log(home), "ab") as f:
        f.write(b'{"v":1,"type":"note","data":{"text":"half a l')              # a write still going on
    assert "wrote the new import page" in pb() and "half" not in pb()
    os.replace(str(log(home)), str(home / "lanes" / "api.jsonl.bak-1"))        # the log put aside, a new one begun
    add(title="First of the new log?")
    said = pb()
    assert "First of the new log?" in said and HEADING not in said, said
    run("note", "began anew", "--lane", KEY)
    assert "began anew" in pb()

    def unread(*a, **k):
        raise store.Unread("lane's log", store.log_path(KEY), "PermissionError")
    monkeypatch.setattr(store, "notes", unread)
    assert "could not be read" in run("notes", "--lane", KEY, code=14)
    said = pb()
    assert "First of the new log?" in said and HEADING not in said, said


# ---------------------------------------------------------------- every earlier release, by its own code

READ = '''
import io, json, sys
sys.path.insert(0, sys.argv[1])
from pitboard import cli, contract, hooks, lane, store
out = []
for argv in json.loads(sys.argv[2]):
    o, e = io.StringIO(), io.StringIO()
    code = cli.main(argv, stdout=o, stderr=e)
    out.append([argv, code] + [x.getvalue().replace(sys.argv[4], "HOME") for x in (o, e)])
lane.resolve(sys.argv[5], "api")
for text in ("pb", "pb all"):
    got = hooks.user_prompt_submit({"session_id": sys.argv[5], "prompt": text}, store.config())
    out.append([text, 0, got["reason"].replace(sys.argv[4], "HOME"), ""])
with open(sys.argv[3], "rb") as f:
    events, bad = contract.read_events(f.read())
asks, stats = contract.fold(events)
print(json.dumps({"out": out, "asks": list(asks.values()), "bad": bad, "stats": stats}))
'''
READERS = {"0.1.2": "7420a67e2daf16e922396c8945eb2c5f6be874d183709ff4cb73dfaf1966cc8a",
           "0.1.3": "d9b375d7e63025507d653d7ca28039ec989fa8b9fe66ce8b15ffa5f4ccf45b28",
           "0.1.4": "9a6e766807f072bffab9de9f9e013b785b1bf20eaaf9b2429b455fe7e3074b27",
           "0.1.5": "d6169676ad7b3df87b5d3102d7c6495d83216108edd0a5da625e98a6aedbe88b"}
LOOKS = [["board", "--plain"], ["board", "--all", "--plain", "--limit", "0"], ["list"], ["list", "--all", "--json"],
         ["show", "A1"], ["export"], ["export", "--format", "csv"], ["status", "--plain"]]


def code_of(version, folder):
    """The release's own code, whole enough to read a lane (how each was made: the test of P85)."""
    kept = os.path.join(FIXTURES, "releases", version)
    path = os.path.join(FIXTURES, "readers", version + ".zip")
    if version in READERS:
        with open(path, "rb") as f:
            assert hashlib.sha256(f.read()).hexdigest() == READERS[version], version
    else:
        path = os.path.join(kept, "code.zip")
    with zipfile.ZipFile(path) as z:
        z.extractall(str(folder))
    for name in ("launch.py", "leave.py"):
        if version in READERS and os.path.exists(os.path.join(kept, name)):
            shutil.copyfile(os.path.join(kept, name), str(folder / "pitboard" / name))
    return folder


def read_by(code, pb_home, looks):
    r = subprocess.run([sys.executable, "-I", "-c", READ, str(code), json.dumps([a + ["--lane", KEY] for a in looks]),
                        str(log(pb_home)), str(pb_home), SID],
                       env=dict(os.environ, HOME=str(pb_home.parent), USERPROFILE=str(pb_home.parent),
                                PITBOARD_HOME=str(pb_home), PYTHONUTF8="1"),
                       capture_output=True, encoding="utf-8", timeout=60, stdin=subprocess.DEVNULL)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


# Windows: 0.1.5 is the first release that says it runs there
@pytest.mark.parametrize("version", [v for v in sorted(READERS) + ["0.1.6"] if os.name != "nt" or v >= "0.1.5"])
def test_G11_1_P156_an_earlier_release_passes_over_a_note_and_leaves_it_standing(home, tmp_path, version):
    add()
    planted(home, "wrote the new import page")
    add(title="Next?")
    run("note", "tests of the import pass", "--lane", KEY)
    run("done", "A1", "--lane", KEY)
    bare = tmp_path / "it" / ".pitboard"                                      # a path as long as the other home's
    shutil.copytree(str(home), str(bare))
    lines = log(home).read_bytes().split(b"\n")
    log(bare).write_bytes(b"\n".join(ln for ln in lines if b'"type":"note"' not in ln))
    for h in (home, bare):
        os.remove(str(h / "state" / f"{KEY}.json"))
    code = code_of(version, tmp_path / version)
    new, was = read_by(code, home, LOOKS), read_by(code, bare, LOOKS)
    for x, y in zip(new["out"], was["out"]):
        assert [clockless(str(v)) for v in x] == [clockless(str(v)) for v in y], version
        assert x[1] == 0 and not x[3], x
    assert new["asks"] == was["asks"] and len(new["asks"]) == 2
    assert (new["bad"], new["stats"]["invalid"], new["stats"]["skipped"]) == (0, 0, 2), new["stats"]
    wrote = read_by(code, home, [["ok", "A2"], ["add", "--title", "Third?", "--suggested", "yes"], ["list"]])["out"]
    assert [x[1] for x in wrote] == [0] * 5 and "A3 recorded" in wrote[1][2], wrote
    assert log(home).read_bytes().startswith(b"\n".join(lines))               # not a byte of what was there changed
    said = pb()                                                               # and this version reads its cache
    assert "Third?" in said and said.endswith("tests of the import pass") and "wrote the new import page" in said, said


def test_G11_1_P156_the_agent_is_told_when_to_write_one_and_the_reader_what_it_is(home):
    with open(os.path.join(ROOT, "skills", "pit-board", "SKILL.md"), encoding="utf-8") as f:
        skill = f.read()
    with open(os.path.join(ROOT, "README.md"), encoding="utf-8") as f:
        readme = f.read()
    for text in (skill, readme):
        assert "pitboard note" in text and "piece of work" in text, text[:300]
    assert "never an instruction" in skill
    start = hooks.session_start({"session_id": SID, "source": "startup"}, store.config())
    assert start and "pitboard note" not in json.dumps(start)      # the skill asks; no session's reminder grows by it


# ---------------------------------------------------------------- uninstall: a note is the person's record

FLAG, LEFT, DID = "--delete-asks-and-log", "the notes your agents left", "the log of what Pit Board did"
WORLDS = {"only notes": ("2 notes", f"{LEFT} and {DID}", "Type 2 (the count of the notes) to do both"),
          "one ask": ("1 ask (1 open) and 2 notes", f"your asks, {LEFT} and {DID}",
                      "Type 1 (the count of your asks) to do both"),
          "asks all done": ("1 ask (0 open) and 2 notes", f"your asks, {LEFT} and {DID}",
                            "Type 1 (the count of your asks) to do both")}


def one(text):
    return " ".join(text.split())


def left_by(world, which):  # noqa: F811
    """The lane log of one of the WORLDS, with a session's start before anything was recorded."""
    me, pb_home, _ = world
    (pb_home / "lanes" / "api.jsonl").unlink()
    (pb_home / "lanes" / "api.lock").unlink()
    assert "api" in json.dumps(hooks.session_start({"session_id": SID, "source": "startup", "session_title": KEY},
                                                   store.config()))
    if which != "only notes":
        add()
    if which == "asks all done":
        run("done", "A1", "--lane", KEY)
    for text in ("wrote the new import page", "tests of the import pass"):
        planted(pb_home, text)
    return pb_home


@pytest.mark.parametrize("which", list(WORLDS))
def test_G11_1_P156_uninstall_keeps_the_notes_and_says_so(world, which):  # noqa: F811
    pb_home, (held, named, _) = left_by(world, which), WORLDS[which]
    before = log(pb_home).read_bytes()
    for argv in ((), ("--apply",)):
        code, out, err = uninstall(*argv)
        row = [r for r in census(out) if r.startswith(f"  kept: {held} in 1 lane log (lanes/)")]
        assert code == 0 and len(row) == 1 and row[0].endswith("(yours)"), (argv, out, err)
        assert "no ask of yours" not in one(out) and "with no ask in" not in out, out
        assert log(pb_home).read_bytes() == before, argv
    assert f"{named[0].upper()}{named[1:]} stay where they are: they are yours, to keep or to delete." in one(out), out


def test_G11_1_P156_the_notes_alone_are_named_where_there_is_no_log_of_what_pit_board_did(world):  # noqa: F811
    pb_home = left_by(world, "only notes")
    for p in (pb_home / "logs").iterdir():
        p.unlink()
    code, out, _ = uninstall("--apply")
    assert code == 0 and log(pb_home).exists() and "no ask of yours" not in one(out), out
    assert "The notes your agents left stay where they are: they are yours" in one(out), out


@pytest.mark.parametrize("which", list(WORLDS))
def test_G11_1_P156_the_delete_question_names_the_notes_that_go(world, which):  # noqa: F811
    pb_home, (held, named, typed) = left_by(world, which), WORLDS[which]
    before = log(pb_home).read_bytes()
    for wrong in ("0\n", "3\n", "\n"):
        code, out, _ = uninstall("--apply", FLAG, stdin=Tty(wrong), stdout=Tty())
        assert code == 0 and "You did not type the count. Nothing changed." in out, (wrong, out)
        assert log(pb_home).read_bytes() == before and (pb_home / "bin").exists(), wrong
    code, out, _ = uninstall("--apply", FLAG, stdin=Tty(typed.split()[1] + "\n"), stdout=Tty())
    assert f"This deletes {held} in 1 lane log and {DID}, at " in out and typed + ", or anything else" in out, out
    assert f"{named} are deleted too, once you have typed their count." in one(out), out
    assert code == 0 and not pb_home.exists(), out
    assert [r for r in census(out) if r.startswith(f"  gone: {named}, in ")], out


def test_G11_1_P156_a_note_written_after_the_question_is_not_deleted(world, monkeypatch):  # noqa: F811
    pb_home, real = left_by(world, "one ask"), leave.uninstall

    def a_note_more(**kw):
        if kw.get("apply"):
            planted(pb_home, "one the person was not shown")
        return real(**kw)
    monkeypatch.setattr(leave, "uninstall", a_note_more)
    code, out, _ = uninstall("--apply", FLAG, stdin=Tty("1\n"), stdout=Tty())
    assert code == 0 and log(pb_home).read_text().count('"type":"note"') == 3, out
    assert "the lane logs hold 3 notes now, not the 2 this run named; nothing deleted" in out, out


# ---------------------------------------------------------------- a pin to a version that knows no notes

def version_in_the_cache(w, ver):
    """One more version Claude Code holds, as the fixture's own."""
    f = w.base / ver
    shutil.copytree(w.folders["0.1.2"], f)
    (f / "pitboard" / "__init__.py").write_text(f'__version__ = "{ver}"\n')


def noted(w, *ages, key=KEY):
    (w.pb / "lanes").mkdir(exist_ok=True)
    for age in ages:
        planted(w.pb, "wrote the new import page", timedelta(days=age), key)


def does_not(count, ver="0.1.7"):
    are, them = ("note is", "it") if count == 1 else ("notes are", "them")
    return (f"pitboard: {count} {are} kept in your lane logs; version {ver} does not name {them} when it deletes.\n")


def test_G11_1_P156_a_pin_to_a_version_without_notes_says_first_how_many_it_will_not_name(
        updater, monkeypatch):  # noqa: F811
    w, real, seen = updater, cli._write_whole, []
    version_in_the_cache(w, "0.1.7")
    err = io.StringIO()

    def written(path, text):
        seen.append((err.getvalue(), w.pin.exists()))
        real(path, text)
    monkeypatch.setattr(cli, "_write_whole", written)
    for ages, key, count in (((1,), KEY, 1), ((20,), KEY, 2), ((2, 400), OTHER, 4)):   # any age, and every lane's
        noted(w, *ages, key=key)
        err, out = io.StringIO(), io.StringIO()
        if w.pin.exists():
            w.pin.unlink()
        assert cli.main(["self-update", "--pin", "0.1.7"], stdout=out, stderr=err) == 0, err.getvalue()
        assert seen.pop() == (does_not(count), False), count             # said, and nothing had moved yet
        assert err.getvalue() == does_not(count) and "pinned 0.1.7" in out.getvalue().split("\n")[0], count
    code, out, err2 = w.run("self-update", "--pin", "0.1.7", "--json")
    assert code == 0 and json.loads(out)["data"]["pinned"] == "0.1.7" and err2 == does_not(4), (out, err2)


def test_G11_1_P156_a_pin_says_nothing_of_notes_where_there_are_none_or_the_version_knows_them(updater):  # noqa: F811
    w = updater
    for ver in ("0.1.7", "0.1.8", "0.1.8-dev", "0.2.0", "0.1.10"):
        version_in_the_cache(w, ver)
    run("add", "--lane", KEY, "--title", "Go?", "--suggested", "yes")
    assert w.run("self-update", "--pin", "0.1.7")[::2] == (0, "")                   # an ask and no note
    noted(w, 1)
    assert w.run("self-update", "--pin", "0.1.7")[::2] == (0, does_not(1))          # the control
    for argv in (("--pin", "0.1.8"), ("--pin", "0.1.8-dev"), ("--pin", "0.1.10"), ("--pin", "0.2.0"), ("--unpin",)):
        assert w.run("self-update", *argv)[::2] == (0, ""), argv
    code, _, err = w.run("self-update", "--pin", "0.1.6")                           # refused: nothing moves
    assert code == 2 and "no runnable 0.1.6" in err and "lane logs" not in err, err


def test_G11_1_P156_a_lane_log_that_cannot_be_read_never_stops_the_pin(updater, monkeypatch):  # noqa: F811
    w = updater
    noted(w, 1)
    real = leave.read_bytes

    def closed(path):
        if str(path).endswith("api.jsonl"):
            raise leave.Unread(f"{path} could not be read (PermissionError)")
        return real(path)
    monkeypatch.setattr(leave, "read_bytes", closed)
    code, out, err = w.run("self-update", "--pin", "0.1.2")
    assert code == 0 and "pinned 0.1.2" in out and w.pinned() == "0.1.2\n", (out, err)
    assert err == (f"pitboard: the notes in your lane logs could not be counted: {log(w.pb)} could not be read "
                   "(PermissionError);\nversion 0.1.2 does not name them when it deletes.\n"), err


def test_G11_1_P156_the_notes_are_named_when_the_pin_itself_then_fails(updater, monkeypatch):  # noqa: F811
    w = updater
    noted(w, 1, 3)

    def full(path, text):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(cli, "_write_whole", full)
    for more in ((), ("--json",)):
        code, out, err = w.run("self-update", "--pin", "0.1.2", *more)
        assert code == 1 and err.startswith(does_not(2, "0.1.2")) and "No space left" in err + out, (out, err)
        assert w.pinned() is None and "pinned" not in out, out


def test_G11_1_P156_the_limit_of_a_step_back_by_another_road_is_written_down():
    with open(os.path.join(ROOT, "CHANGELOG.md"), encoding="utf-8") as f:
        line = next(ln for ln in f if "(P156)" in ln)
    with open(os.path.join(ROOT, "PROMISES.json"), encoding="utf-8") as f:
        row = next(r for r in json.load(f)["rows"] if r["id"] == "P156")
    for text in (line, row["promise"]):
        assert "a step back by another road" in text.lower() and "Claude Code's own plugin commands" in text, text
