"""P84 (G11.1): one printed list of every lane's asks on a machine, each line led by the lane's name and the ask's ID,
every time in the operator's own zone. Its first default order (deadline first, then severity, then lane, no deadline
last) is now `--sort deadline`: P94, the owner's word, made the default the order by what is stopped.

Seen 2026-11-25: the board, the list and the reminder each show one lane; only the data export shows every lane side
by side, with its times in UTC. A coordinator's own numbered list for the operator can retire once this list exists.
"""
import io
import json
import os
import stat

import pytest

from conftest import IS_ROOT, before_windows_lines, unreadable

from pitboard import cli, leave, render, store

LANES = {"web-shop": "Web Shop", "api-server": "API Server", "night-batch": "Night Batch"}


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("PITBOARD_HOME", str(tmp_path / "pb"))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("PITBOARD_MACHINE", "studio-1")
    monkeypatch.setenv("PITBOARD_TZ", "America/New_York")
    monkeypatch.setenv("CLAUDE_ENV_FILE", str(tmp_path / "env.sh"))
    monkeypatch.setenv("NO_COLOR", "1")
    for k in ("PITBOARD_LANE", "CLAUDE_CODE_SESSION_ID", "TMUX_PANE", "COLUMNS"):
        monkeypatch.delenv(k, raising=False)
    for n, (key, name) in enumerate(LANES.items()):
        obj = {"session_id": f"00000000-0000-4000-8000-00000000084{n}", "hook_event_name": "session-start",
               "source": "startup", "cwd": "/home/user/project", "session_title": name}
        assert run("hook", "session-start", stdin=json.dumps(obj))[0] == 0
    add("web-shop", "Cheaper courier?", "--severity", "can-wait")                              # A1
    add("web-shop", "Raise the price?", "--deadline", "2031-03-01 09:00")                       # A2
    add("api-server", "Deploy now?", "--deadline", "2031-02-01 09:00")                          # A1
    add("api-server", "Rotate the key?", "--severity", "urgent")                                # A2
    add("night-batch", "Skip tonight?", "--deadline", "2031-02-01 09:00")                       # A1
    assert run("add", "--lane", "night-batch", "--kind", "hand", "--title", "Plug in the disk", "--step", "Plug it in",
               "--yours", "device")[0] == 0
    add("night-batch", "Old question?")                                                         # A3, done
    assert run("done", "A3", "--lane", "night-batch")[0] == 0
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


def add(key, title, *more):
    assert run("add", "--lane", key, "--title", title, "--suggested", "yes", *more)[0] == 0


def everything(top):
    found = {}
    for d, dirs, files in os.walk(top):
        for n in dirs + files:
            p = os.path.join(d, n)
            st = os.lstat(p)
            found[os.path.relpath(p, top)] = (st.st_mode, st.st_mtime_ns, st.st_size,
                                              open(p, "rb").read() if stat.S_ISREG(st.st_mode) else None)
    return found


def asks_of(text):
    """The lines of a printed list that are its asks. P155: where the way after a cut would leave the ask's own words
    fewer than 30 columns, it stands whole on the line under that ask's line, and names it; where even then they would
    get fewer than 20, the words stand whole on the indented lines under it."""
    lines, got = text.splitlines(), []
    for i, ln in enumerate(lines):
        if ln.startswith("    "):
            assert got and not got[-1].endswith("…"), (i, lines)
            continue
        if ln.startswith("pitboard show "):
            assert got and got[-1].endswith("…") and ln.split()[2] == got[-1][len(led_by(got[-1])[0][0]):].split()[0], \
                (i, lines)
            continue
        got.append(ln)
    return got


def led_by(text):
    """[(lane name, ask ID)] of a printed list: what each line is led by."""
    got = []
    for ln in text.splitlines():
        name = next((n for n in LANES.values() if ln.startswith(n + " ")), None)
        got.append((name, ln[len(name or ""):].split()[0]) if name else (None, ln))
    return got


def own_lines(out):
    """The list's own lines. On Windows a list that names `pitboard` ends with the sentence for PowerShell and its one
    line (P298, P304): that line is typed as it stands, so it is never broken, and the width does not hold it."""
    if os.name == "nt" and leave.TYPED.search(out):
        return before_windows_lines(out).splitlines()
    assert "PowerShell" not in out, out
    return out.splitlines()


def test_G11_1_P84_one_list_of_every_lanes_asks_led_by_lane_and_id_deadline_first(home, monkeypatch):
    for p in (home / "pb" / "state").glob("*.json"):           # the lanes' caches gone: a read must not make them
        p.unlink()
    before = everything(home / "pb")
    code, out, err = run("list", "--all-lanes", "--sort", "stopped")                # no lane given, no session: it needs none
    assert (code, err) == (0, ""), (code, err)
    assert everything(home / "pb") == before                   # nothing written: no lane log, no cache, no lock
    # P94, the owner's word over this row's deadline first: by what is stopped (none of these says it, so the five
    # that are not can-wait stand together), then the urgent one, then the longest waiting; the can-wait one last
    assert led_by("\n".join(asks_of(out))) == [("API Server", "A2"), ("Web Shop", "A2"), ("API Server", "A1"),
                                                ("Night Batch", "A1"), ("Night Batch", "A2"), ("Web Shop", "A1")], out
    lines = asks_of(out)
    assert max(render.cols(ln) for ln in own_lines(out)) <= 100
    assert "BLINK-RED" in lines[0] and "BLUE" in lines[4] and "YELLOW" in lines[5]
    # P155: at 100 a deadline's ask keeps fewer than 20 columns of its own words after its line's date and wait, so
    # they stand whole on the indented line under it, the operator's zone with them
    words = [ln.strip() for ln in out.splitlines() if ln.startswith("    ")]
    assert "Deploy now? · due Feb 1 9:00 AM ET" in words and "Raise the price? · due Mar 1 9:00 AM ET" in words, out
    assert "stops nothing yet · Cheaper courier?" in lines[5]
    code, by_deadline, _ = run("list", "--all-lanes", "--sort", "deadline")                # the order this row first had
    assert led_by("\n".join(asks_of(by_deadline))) == [("API Server", "A1"), ("Night Batch", "A1"), ("Web Shop", "A2"),
                                                        ("API Server", "A2"), ("Night Batch", "A2"), ("Web Shop", "A1")]
    starts = {ln.index(" A") for ln in lines}                  # one column for the lane, one for the ID
    assert len(starts) == 1, lines
    # a cut line with P89's way under it: at 100 the hand ask's words stand whole on their own line, so it is read at
    # 130, where they keep 30 columns but not all of them
    monkeypatch.setenv("COLUMNS", "130")
    raw = run("list", "--all-lanes", "--sort", "stopped")[1]
    monkeypatch.delenv("COLUMNS")
    lines, raw = asks_of(raw), raw.splitlines()
    assert "Deploy now? · due Feb 1 9:00 AM ET" in lines[2] and "· due Mar 1 9:00 AM ET" in lines[1]   # whole at 130
    assert "stops: not said · YO" in lines[4]                                                         # YOUR HAND: ..., cut
    at = raw.index(lines[4])
    assert lines[4].endswith("…") and raw[at + 1] == "pitboard show A2 --lane night-batch"

    code, out, _ = run("list", "--all-lanes", "--all")         # every ask, the closed one too
    assert code == 0 and ("Night Batch", "A3") in led_by(out) and len(asks_of(out)) == 7 and "DONE" in out
    code, out, _ = run("list", "--all-lanes", "--sort", "lane")
    assert [x[0] for x in led_by("\n".join(asks_of(out)))] == ["API Server"] * 2 + ["Night Batch"] * 2 + ["Web Shop"] * 2
    monkeypatch.setenv("COLUMNS", "40")                        # within the terminal's width, as the list is
    code, out, _ = run("list", "--all-lanes", "--sort", "stopped")
    assert code == 0 and max(render.cols(ln) for ln in own_lines(out)) <= 40 and len(own_lines(out)) == 6
    monkeypatch.delenv("COLUMNS")

    code, out, _ = run("list", "--all-lanes", "--json")
    obj = json.loads(out)
    assert [(a["lane"], a["ask"]) for a in obj["asks"]] == [("api-server", "A2"), ("web-shop", "A2"), ("api-server", "A1"),
                                                            ("night-batch", "A1"), ("night-batch", "A2"), ("web-shop", "A1")]
    assert obj["data"] == {"lanes": 3, "unread": []}

    if not IS_ROOT:                                           # a lane that cannot be read is said, never left out
        give_back = unreadable(store.log_path("night-batch"))
        try:
            code, out, _ = run("list", "--all-lanes", "--sort", "stopped")
        finally:
            give_back()
        out = "\n".join(own_lines(out))
        assert code == 0 and out.endswith("\n1 lane could not be read: night-batch") and len(asks_of(out)) == 5
    for key in LANES:                                          # nothing open anywhere is said, never an empty answer
        for i in ("A1", "A2"):
            run("withdraw", i, "--lane", key, "--reason", "over")
    assert run("list", "--all-lanes")[1] == "no open ask in 3 lanes\n"
    monkeypatch.setenv("PITBOARD_LANE", "web-shop")            # one lane's list is as it was; the reader's own (P425)
    code, out, _ = run("list", "--lane", "web-shop", "--all")
    assert code == 0 and not out.startswith("Web Shop") and len(own_lines(out)) == 2
