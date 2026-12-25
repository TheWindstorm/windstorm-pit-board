"""P85 (G1.13): an ask can name the lane it is held for, in a field of its own that need not be there.

A coordinator keeps asks of other lanes on its own board: `pitboard add --held-for '<that lane's name>'` says whose each
one is, and every list, the page and `show` say it. The field is new data in a lane's log, which copies of earlier
releases read too: each of them reads such a log as it reads the same log without the field, and an answer it writes
there leaves the field standing.

The earlier releases' own code reads here, as it was tagged: tests/fixtures/readers/<version>.zip, made by
    git archive --format=zip -9 -o tests/fixtures/readers/V.zip vV pitboard ':!pitboard/launch.py' \
        ':!pitboard/leave.py' ':!pitboard/setup.py' ':!pitboard/folder.py'
with the launch.py and leave.py kept in tests/fixtures/releases/<version>/; for 0.1.6 the code.zip kept there.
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

import pytest

from pitboard import cli, contract as c, page, render, store, timefmt

FIXTURES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")
READERS = {"0.1.2": "7420a67e2daf16e922396c8945eb2c5f6be874d183709ff4cb73dfaf1966cc8a",
           "0.1.3": "d9b375d7e63025507d653d7ca28039ec989fa8b9fe66ce8b15ffa5f4ccf45b28",
           "0.1.4": "9a6e766807f072bffab9de9f9e013b785b1bf20eaaf9b2429b455fe7e3074b27",
           "0.1.5": "d6169676ad7b3df87b5d3102d7c6495d83216108edd0a5da625e98a6aedbe88b"}
KEY, FOR = "desk", "Billing API"
READ = '''
import io, json, sys
sys.path.insert(0, sys.argv[1])
from pitboard import cli, contract
out = []
for argv in json.loads(sys.argv[2]):
    o, e = io.StringIO(), io.StringIO()
    code = cli.main(argv, stdout=o, stderr=e)
    out.append([argv, code] + [x.getvalue().replace(sys.argv[4], "HOME") for x in (o, e)])
with open(sys.argv[3], "rb") as f:
    events, bad = contract.read_events(f.read())
asks, stats = contract.fold(events)
print(json.dumps({"out": out, "asks": list(asks.values()), "bad": bad,
                  "stats": {k: stats[k] for k in ("invalid", "skipped")}}))
'''
LOOKS = [["board", "--plain"], ["board", "--all", "--plain", "--limit", "0"], ["list"], ["list", "--all", "--json"],
         ["show", "A1"], ["show", "A2", "--json"], ["export", "--format", "csv"]]


def run(*argv, code=0):
    out, err = io.StringIO(), io.StringIO()
    got = cli.main(list(argv), stdout=out, stderr=err)
    assert got == code, (argv, got, out.getvalue(), err.getvalue())
    return out.getvalue() + err.getvalue()


@pytest.fixture
def home(tmp_path, monkeypatch):
    for k in [k for k in os.environ if k.startswith(("PITBOARD_", "CLAUDE", "TMUX"))] + ["NO_COLOR"]:
        monkeypatch.delenv(k, raising=False)
    for k, v in (("PITBOARD_HOME", str(tmp_path / "pb")), ("HOME", str(tmp_path / "home")),
                 ("PITBOARD_MACHINE", "studio-1"), ("PITBOARD_TZ", "America/New_York"), ("COLUMNS", "200")):
        monkeypatch.setenv(k, v)
    (tmp_path / "home").mkdir()
    return tmp_path / "pb"


def ask(ref):
    return next(a for a in store.all_asks(KEY).values() if a["ask"] == ref)


def made():
    """A lane's log with the field said at the start, said later by an update alone, taken off, and never said."""
    a = ("--lane", KEY)
    run("add", *a, "--title", "Raise the price?", "--suggested", "yes", "--stops", "the launch", "--held-for", FOR)
    run("add", *a, "--title", "Sign the form", "--kind", "hand", "--step", "Sign it", "--yours", "signature")
    run("update", *a, "A2", "--held-for", "  Docs \n Site ")
    run("add", *a, "--title", "Use the old name?", "--suggested", "no", "--held-for", FOR)
    run("update", *a, "A3", "--held-for", "")
    run("add", *a, "--title", "Mine alone?", "--suggested", "yes", "--severity", "can-wait")
    return [ask(f"A{n}")["held_for"] for n in (1, 2, 3, 4)]


def code_of(version, folder):
    """The release's own code, whole enough to read a lane, in a folder of its own."""
    kept = os.path.join(FIXTURES, "releases", version)
    if version in READERS:
        path = os.path.join(FIXTURES, "readers", version + ".zip")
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


def read_by(code, pb, looks):
    r = subprocess.run([sys.executable, "-I", "-c", READ, str(code), json.dumps([a + ["--lane", KEY] for a in looks]),
                        str(pb / "lanes" / f"{KEY}.jsonl"), str(pb)],
                       env=dict(os.environ, PITBOARD_HOME=str(pb), PYTHONUTF8="1"),
                       capture_output=True, encoding="utf-8", timeout=60, stdin=subprocess.DEVNULL)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def without(text):
    """What was read, without the field itself: a view that shows an event's data as it stands shows it there. The folds
    go too: those releases fold such a line at the width, so with the field in it the line breaks at another word."""
    text = re.sub(r"(?:\\n|\s)+", " ", text)                     # `\\n`: a line's end inside --json
    q = r'\\?"'                                               # `show --json` holds the plain text, its quotes escaped
    field = q + "held_for" + q + ": " + q + r'[^"\\]*' + q
    return re.sub(r",\s*" + field + "|" + field + r",\s*", "", text)


def test_G1_13_P85_an_ask_names_the_lane_it_is_held_for_and_every_earlier_release_reads_its_log_as_before(
        home, tmp_path):
    assert made() == [FOR, "Docs Site", "", ""]
    plain = tmp_path / "plain"                              # the same log with the field taken out of each line
    shutil.copytree(str(home), str(plain))
    log = plain / "lanes" / f"{KEY}.jsonl"
    events = [json.loads(ln) for ln in log.read_text(encoding="utf-8").splitlines()]
    assert sum("held_for" in e["data"] for e in events) == 4
    for e in events:
        e["data"].pop("held_for", None)
    log.write_bytes(b"".join(c.serialize(e) for e in events))
    os.remove(str(plain / "state" / f"{KEY}.json"))
    # Windows: 0.1.5 is the first release that says it runs there
    read = [v for v in sorted(READERS) + ["0.1.6"] if os.name != "nt" or v >= "0.1.5"]
    for v in read:
        # two homes whose paths are as long as each other: 0.1.5 and later print the path
        code, old, bare = code_of(v, tmp_path / v), tmp_path / f"home-{v}", tmp_path / f"bare-{v}"
        shutil.copytree(str(home), str(old))
        shutil.copytree(str(plain), str(bare))
        for _ in range(3):                                  # the board's clock may turn between the two reads
            new, was = read_by(code, old, LOOKS), read_by(code, bare, LOOKS)
            faults = [(x[0], x[1:], y[1:]) for x, y in zip(new["out"], was["out"])
                      if (x[1], without(x[2]), x[3]) != (y[1], without(y[2]), y[3])]
            if not faults:
                break
        assert not faults, (v, faults[0])
        assert all(x[1] == 0 and x[2] and not x[3] for x in new["out"]), (v, new["out"])
        assert new["asks"] == was["asks"] and len(new["asks"]) == 4, v
        assert (new["bad"], new["stats"]) == (0, {"invalid": 0, "skipped": 0}), (v, new["stats"])     # none passed over
        # and what it writes there leaves the field standing for this version
        wrote = read_by(code, old, [["ok", "A1"], ["update", "A2", "--why", "it is due"], ["list"]])["out"]
        assert [x[1] for x in wrote] == [0, 0, 0], (v, wrote)
        os.environ["PITBOARD_HOME"] = str(old)              # the fixture's monkeypatch puts it back
        assert [ask(f"A{n}")["held_for"] for n in (1, 2, 3, 4)] == [FOR, "Docs Site", "", ""], v
        assert ask("A1")["answer"] == "yes" and "held for Docs Site" in run("board", "--plain", "--lane", KEY), v


def test_G1_13_P85_every_view_says_whose_ask_it_is_and_nothing_where_it_is_not_said(home):
    made()
    for argv in (("board", "--plain"), ("list",), ("list", "--all-lanes", "--sort", "stopped"), ("board", "--all", "--plain")):
        out = run(*argv, *(() if "--all-lanes" in argv else ("--lane", KEY)))
        assert f"Raise the price? · held for {FOR}" in out, (argv, out)
        assert "signature or consent · held for Docs Site" in out, (argv, out)
        assert out.count("held for") == 2, (argv, out)
    assert f"held_for: {FOR}" in run("show", "A1", "--lane", KEY)
    assert "\nheld_for" not in run("show", "A4", "--lane", KEY)
    data = json.loads(run("list", "--json", "--lane", KEY))
    assert {a["ask"]: a["held_for"] for a in data["asks"]} == {"A1": FOR, "A2": "Docs Site", "A3": "", "A4": ""}
    text = page.build()
    assert text.count("<dt>held for</dt>") == 2 and f"<dt>held for</dt><dd>{FOR}</dd>" in text
    said = render.reminder_text(KEY, KEY, "studio-1", list(store.all_asks(KEY).values()),
                                timefmt.zone("America/New_York"))
    assert f"Raise the price? Held for {FOR}. Suggested: yes." in said and "Sign the form. Held for Docs Site." in said
    assert said.count("Held for") == 2


@pytest.mark.parametrize("title, said", [
    ("Raise the price?", "Raise the price?"), ("Raise the price", "Raise the price."), ("Raise it.", "Raise it."),
    ("Raise it…", "Raise it…"), ("Raise it now!", "Raise it now!"), ("上げますか？", "上げますか？"),
    ("One of three:", "One of three:"),
    ('Say "Go?"', 'Say "Go?"'), ("Raise it (by 5)", "Raise it (by 5)."), ("Raise A2", "Raise A2.")])
def test_G1_13_P85_the_sessions_note_ends_a_title_before_what_it_says_next(home, title, said):
    """The title ran on into the words after it: `Raise the price Suggested: yes.` One end mark, never two."""
    for n, (more, then) in enumerate((((), " Suggested: yes."), (("--held-for", "Billing API"),
                                                                " Held for Billing API. Suggested: yes.")), 1):
        run("add", "--lane", KEY, "--title", title, "--suggested", "yes", *more)
        note = render.reminder_text(KEY, KEY, "studio-1", list(store.all_asks(KEY).values()),
                                    timefmt.zone("America/New_York"))
        item = next(ln for ln in note.split("\n") if ln.startswith(f"- A{n} ["))
        assert item.endswith(f"] {said}{then}"), item
    run("add", "--lane", KEY, "--kind", "hand", "--title", title, "--step", "Do it", "--yours", "card")
    note = render.reminder_text(KEY, KEY, "studio-1", list(store.all_asks(KEY).values()),
                                timefmt.zone("America/New_York"))
    assert next(ln for ln in note.split("\n") if ln.startswith("- A3 [")).endswith(f"] {said}"), note


def test_G1_13_P85_the_name_is_kept_as_a_lanes_name_is_and_an_ask_is_never_refused_for_it(home):
    long = "The Lane With A Name " * 8
    out = run("add", "--lane", KEY, "--title", "Long?", "--suggested", "yes", "--held-for", long)
    assert ask("A1")["held_for"] == c.kept_name(long) and len(ask("A1")["held_for"]) == c.LANE_NAME_MAX, out
    out = run("add", "--lane", KEY, "--title", "Empty?", "--suggested", "yes", "--held-for", "  ")
    assert ask("A2")["held_for"] == "" and "--held-for came with no words: not read." in out, out
    run("add", "--lane", KEY, "--title", "Secret?", "--suggested", "yes", "--held-for", "x password=hunter2abc")
    assert "hunter2abc" not in json.dumps(ask("A3")) and c.MASK in ask("A3")["held_for"]
    assert store.damage(KEY, store.read_state(KEY)) is None


@pytest.mark.parametrize("bad", [7, "two\nlines", "n" * 121])
def test_G1_13_P85_a_value_that_is_no_name_breaks_the_format(bad):
    ev = c.make_event("asked", uid=c.new_id(), ask="A1", lane=KEY, lane_name=KEY, machine="studio-1", session_id=None,
                      by="agent", data={"kind": "question", "severity": "blocking", "title": "T?", "suggested": "yes",
                                        "source": "agent", "held_for": bad})
    assert [e for e in c.errors_of(ev) if e.startswith("held_for must be ")], c.errors_of(ev)


def test_G1_13_P85_a_cache_an_earlier_reader_made_is_not_taken_for_one_that_holds_the_field(home):
    """0.1.7 folds the same log without the field and writes the lane's cache: read as it is, the name would be lost."""
    made()
    path = home / "state" / f"{KEY}.json"
    st = json.loads(path.read_text(encoding="utf-8"))
    for a in st["asks"]:
        a.pop("held_for")
    st["reader"] = 3
    path.write_text(json.dumps(st), encoding="utf-8")
    assert run("list", "--lane", KEY).count("held for") == 2


def test_G1_13_P85_the_skill_tells_a_lane_to_say_whose_ask_it_holds():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    with open(os.path.join(root, "skills", "pit-board", "SKILL.md"), encoding="utf-8") as f:
        assert "`--held-for '<that lane's name>'`" in f.read()
