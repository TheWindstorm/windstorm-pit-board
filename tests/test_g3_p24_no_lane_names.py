"""P24 (G3): with no lane given, a command says how many lanes the computer has and names none of them.

Seen 2026-11-23: `which lane? Pass --lane KEY. Lanes on this machine: <keys>` put the key of every other lane on the
computer (made from session names and folder names) into the transcript of whichever agent ran the command. The stop
now leads the agent to its own key, from where it was told it; the lanes are named only by `pitboard lanes`, which
is the person's to ask.
"""
import io
import json

import pytest

from conftest import before_windows_lines
from pitboard import cli, lane as L

SIDS = [f"00000000-0000-4000-8000-00000000024{n}" for n in range(3)]
NAMES = ["Web Shop", "Night Batch", "Tax Return 2026"]
KEYS = ["web-shop", "night-batch", "tax-return-2026"]
WHERE = ('Your own key: this session\'s first Pit Board line says it (you are lane "..." (key ...)),\n'
         "and the session start set it as PITBOARD_LANE. `pitboard lanes` names them all: the person's to ask.\n")


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("PITBOARD_HOME", str(tmp_path / "pb"))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("PITBOARD_MACHINE", "studio-1")
    monkeypatch.setenv("CLAUDE_ENV_FILE", str(tmp_path / "env.sh"))
    for k in ("PITBOARD_LANE", "CLAUDE_CODE_SESSION_ID", "TMUX_PANE", "NO_COLOR", "COLUMNS", "PITBOARD_HUB_URL"):
        monkeypatch.delenv(k, raising=False)
    return tmp_path


def run(*argv, stdin=""):
    out, err = io.StringIO(), io.StringIO()
    real = cli.sys.stdin
    cli.sys.stdin = io.StringIO(stdin)
    try:
        code = cli.main(list(argv), stdout=out, stderr=err)
    finally:
        cli.sys.stdin = real
    return code, out.getvalue(), err.getvalue()


def start(n):
    """A session starts under its name, and its lane gets an ask: the lane has a log."""
    obj = {"session_id": SIDS[n], "hook_event_name": "session-start", "source": "startup",
           "cwd": "/home/user/project", "session_title": NAMES[n]}
    assert run("hook", "session-start", stdin=json.dumps(obj))[0] == 0
    assert run("add", "--lane", KEYS[n], "--title", "Merge now?", "--suggested", "yes")[0] == 0


COMMANDS = (("add", "--title", "Ship it?", "--suggested", "yes"), ("board", "--plain"), ("list",), ("lane",),
            ("ok", "A1"), ("show", "A1"))


def test_G3_P24_with_no_lane_given_the_count_is_said_and_no_lane_is_named(home, monkeypatch):
    faults = []

    def stops(count_words, more=""):
        want = f"pitboard: which lane? Pass --lane KEY. {count_words}\n" + WHERE
        for argv in COMMANDS:
            code, out, err = run(*argv)
            err = before_windows_lines(err)                     # it names `pitboard lanes`: test_G7_7_P298_on_windows_a_refusals_way_on_carries_it
            if (code, out) != (3, "") or err != (more + want if more else want):
                faults.append(f"{' '.join(argv)} with {count_words!r}: exit {code}, {out!r}\n{err}")
            for word in KEYS + NAMES:
                if word in out + err:
                    faults.append(f"{' '.join(argv)}: a lane is named: {word}")
            if max(len(ln) for ln in err.splitlines() or [""]) > 100:
                faults.append(f"{' '.join(argv)}: a line is over the CLI's 100 columns")

    stops("This computer has no lane yet.")
    start(0)
    stops("This computer has 1 lane.")
    start(1)
    start(2)
    stops("This computer has 3 lanes.")
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "00000000-0000-4000-8000-0000000000ff")   # a session the map lacks
    stops("This computer has 3 lanes.")

    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", SIDS[0])      # the map cannot be read (P103): still no lane named
    with open(L.map_path(), "w") as f:
        f.write("{ cut")
    code, out, err = run("add", "--title", "Ship it?", "--suggested", "yes")
    err = before_windows_lines(err)                             # test_G7_7_P298_on_windows_a_refusals_way_on_carries_it
    if code != 3 or "the lane map could not be read" not in err or not err.endswith(
            "pitboard: which lane? Pass --lane KEY. This computer has 3 lanes.\n" + WHERE):
        faults.append(f"the map unread: exit {code}\n{err}")
    for word in KEYS + NAMES:
        if word in out + err:
            faults.append(f"the map unread: a lane is named: {word}")
    assert not faults, "\n".join(faults)


def test_G3_P24_pitboard_lanes_names_them_when_asked(home):
    code, out, err = run("lanes")
    assert (code, out, err) == (0, "no lane yet\n", "")
    for n in range(3):
        start(n)
    code, out, err = run("lanes")
    assert (code, err) == (0, "") and out == (
        "3 lanes on this computer:\n"
        "night-batch (Night Batch)\n"
        "tax-return-2026 (Tax Return 2026)\n"
        "web-shop (Web Shop)\n"), out
    code, out, err = run("lanes", "--json")
    assert code == 0 and json.loads(out)["data"]["lanes"] == [
        {"lane": "night-batch", "lane_name": "Night Batch"}, {"lane": "tax-return-2026", "lane_name": "Tax Return 2026"},
        {"lane": "web-shop", "lane_name": "Web Shop"}]
