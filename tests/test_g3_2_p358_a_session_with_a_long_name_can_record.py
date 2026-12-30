"""P358 (G3.2, G3.3): a session whose name is longer than the lane log takes (120 characters) can record.

Seen 2026-12-22 while P282 was built: the name went whole into the lane map, and from there into every event, so every
write from that session was refused with "lane_name must be 1 to 120 characters": its adds, the operator's typed
answers, its done and withdraw. Only a status line that had noted the name by itself had cut it, until the next start.

What holds now: the name is cut for keeping by one rule (contract.kept_name), wherever it is kept or compared. A cut
name ends with a mark made from the whole of it, so two long names that part only after the cut are still two names. A
lane's key holds at most 64 characters of a name, so such names may still give one lane: that is said, on the board and
in the note at the session's start.
"""
import io
import json
import os
import re

import pytest

import test_g10_p54_no_python as P54
from pitboard import cli, contract, hooks, lane, store, winline
from test_g10_p54_no_python import redraw, world  # noqa: F401 (world is the fixture)

SID, OTHER = "00000000-0000-4000-8000-000000000358", "00000000-0000-4000-8000-000000000359"
START = "Release desk: gather what is merged, read each check, write the notes and ask before the tag goes out, for the "
LONG, TWIN = START + "command line tools of the spring", START + "command line tools of the autumn"
KEY = "release-des" "k-gather-what-is-merged-read-each-check-write-the-not"      # G19.3: in two pieces, not a key's shape
MID, MID_TWIN = "Release desk for the command line tools and the web shop of the house, spring", \
    "Release desk for the command line tools and the web shop of the house, autumn"          # past 64, under 120
WAS = "2026-12-14T11:21:48.000Z"
NOTE = ("Another name gives this lane too: \"{}\". A lane is made from the start of a name, 64 characters at most, so "
        "their asks and this session's stand in one list. For a lane of its own, rename a session before its first ask, "
        "so that its name starts with other words.")


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("PITBOARD_HOME", str(tmp_path / "pb"))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("PITBOARD_MACHINE", "studio-1")
    monkeypatch.setenv("PITBOARD_TZ", "America/New_York")
    for k in ("PITBOARD_LANE", "TMUX_PANE", "CLAUDE_ENV_FILE", "CLAUDE_CONFIG_DIR", "COLUMNS"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", SID)
    return tmp_path


def run(*argv, stdin="", sid=SID):
    out, err = io.StringIO(), io.StringIO()
    real, was = cli.sys.stdin, os.environ.get("CLAUDE_CODE_SESSION_ID")
    cli.sys.stdin, os.environ["CLAUDE_CODE_SESSION_ID"] = io.StringIO(stdin), sid
    try:
        code = cli.main(list(argv), stdout=out, stderr=err)
    finally:
        cli.sys.stdin = real
        os.environ["CLAUDE_CODE_SESSION_ID"] = was
    return code, out.getvalue(), err.getvalue()


def hook(event, sid=SID, **more):
    """The hook as Claude Code calls it, its input as recorded in tests/fixtures/hooks."""
    code, out, err = run("hook", event, sid=sid, stdin=json.dumps(dict(
        {"session_id": sid, "hook_event_name": event, "cwd": "/home/user/project"}, **more)))
    assert (code, err) == (0, ""), err
    got = json.loads(out) if out else {}
    return (got.get("hookSpecificOutput") or {}).get("additionalContext") or got.get("reason") or ""


def transcript(tmp_path, title, sid=SID):
    """What /rename leaves: a custom-title record at the end of the session's transcript (contract C3)."""
    p = tmp_path / f"{sid}.jsonl"
    p.write_text("".join(json.dumps(r, separators=(",", ":")) + "\n" for r in (
        {"type": "user", "message": "x"}, {"type": "custom-title", "customTitle": title, "sessionId": sid})),
        encoding="utf-8")
    return str(p)


def old_row(key, name, sid=SID, **more):
    store.ensure_home()
    m = lane.read_map()
    m[sid] = dict({"lane": key, "lane_name": name, "first_seen": WAS, "last_seen": WAS, "reminded": True}, **more)
    store.write_json_atomic(lane.map_path(), m)


def name_of(sid=SID):
    return lane.read_map()[sid]["lane_name"]


def names_in_log(key=KEY):
    return [e["lane_name"] for e in store.read_log(key)[0]]


def is_cut(name, whole):
    """The kept form: the start of the name, then the cut mark, a # and eight characters; 120 at the most."""
    got = re.fullmatch(r"(.*)…#[0-9a-f]{8}", name, re.S)
    return bool(got) and len(name) == 120 and whole.startswith(got.group(1))


ROADS = ("the session start's title", "a transcript read at the first message", "a map from before",
         "a map from before, no hook yet")


@pytest.mark.parametrize("road", ROADS)
def test_G3_2_P358_a_session_with_a_name_over_120_characters_records(home, road):
    """Each way the name reaches Pit Board, then what a session does: an add, typed answers, done, withdraw."""
    assert len(LONG) > 120 and LONG[:120] == TWIN[:120]
    if road == ROADS[0]:
        hook("session-start", source="startup", session_title=LONG)
    elif road == ROADS[1]:
        hook("user-prompt-submit", prompt="hello", transcript_path=transcript(home, LONG))
    else:
        old_row(KEY, LONG)
        if road == ROADS[2]:
            hook("user-prompt-submit", prompt="hello", session_title=LONG)          # no session start: the next hook
            assert is_cut(name_of(), LONG), name_of()
    for n, title in enumerate(("One?", "Two?", "Three?", "Four?"), 1):
        code, out, err = run("add", "--title", title, "--suggested", "yes")
        assert (code, err) == (0, "") and out.startswith(f"A{n} recorded"), (code, out, err)
    said = hook("user-prompt-submit", prompt="ok A1", session_title=LONG)
    assert "the operator approved A1: \"yes\"" in said, said
    assert "the operator declined A2" in hook("user-prompt-submit", prompt="no A2", session_title=LONG)
    assert run("done", "A1")[0] == 0 and run("withdraw", "A3", "--reason", "gone")[0] == 0
    assert [a["status"] for a in store.all_asks(KEY).values()] == ["done", "answered", "withdrawn", "open"]
    assert set(names_in_log()) == {name_of()} and is_cut(name_of(), LONG), (names_in_log(), name_of())
    assert "Another name" not in hook("user-prompt-submit", prompt="pb", session_title=LONG)


def test_G3_2_P358_one_rule_cuts_a_name_and_a_name_that_fits_is_left_as_it_is():
    kept = contract.kept_name
    for name in ("API Server", "x" * 120, "Fix the login… 20261222", "", None):
        assert kept(name) == name
    assert kept("  API Server ") == "API Server"
    for name in (LONG, TWIN, "x" * 121, "名" * 300, "\ud83d" * 130, "a b " * 90):
        got = kept(name)
        assert is_cut(got, name.strip()) and kept(got) == got, got
        assert lane.key_of(got, SID) == lane.key_of(name, SID) and lane.name_key(got) == lane.name_key(name), name
    assert kept(LONG) != kept(TWIN) and lane.name_key(LONG) == KEY == lane.name_key(TWIN)
    assert lane.key_of("Fix the login… 20261222", SID) == "fix-the-login-20261222"


KANJI = "春の出荷の前に、集めた変更を読み、試験の結果を確かめ、告知の文を書く。" * 4          # past 120; no a to z, no digit


def test_G3_2_P358_two_sessions_of_one_long_name_with_no_letter_a_to_z_share_a_lane(home):
    """A key is made of a to z and digits. A long name with none in its first 110 characters gave each session a lane of
    its own, `session-` and its ID, so the asks of one lane were in many. Now the key is made from the whole name."""
    key = lane.name_key(KANJI)
    assert len(KANJI) > 120 and key and re.fullmatch(r"name-[0-9a-f]{8}", key), key
    hook("session-start", sid=OTHER, source="startup", session_title=KANJI)
    assert run("add", "--title", "Theirs?", "--suggested", "yes", sid=OTHER)[0] == 0
    line = run("status", "--plain", stdin=json.dumps({"session_id": SID, "session_name": KANJI}))[1]
    assert "1 ask" in line, line                                       # before its own start is on the map
    said = hook("session-start", source="startup", session_title=KANJI)
    assert "Theirs?" in said and "Another name" not in said, said
    assert run("add", "--title", "Mine?", "--suggested", "yes")[1].startswith("A2 recorded")
    assert {lane.read_map()[s]["lane"] for s in (SID, OTHER)} == {key}
    assert len(names_in_log(key)) == 2 and set(names_in_log(key)) == {contract.kept_name(KANJI)}
    assert "2 asks" in run("status", "--plain", stdin=json.dumps({"session_id": SID, "session_name": KANJI}))[1]


def test_G3_2_P358_that_key_is_one_for_every_form_of_the_name_and_another_name_has_another():
    key = lane.name_key(KANJI)
    for form in (KANJI, f"  {KANJI} ", contract.kept_name(KANJI), contract.logged_name(KANJI)):
        assert lane.name_key(form) == lane.key_of(form, SID) == lane.key_of(form, OTHER) == key, form
    assert contract.LANE_KEY.match(key) and lane.name_key(KANJI + "秋") not in (key, None)
    assert lane.name_key(KANJI + " api") not in (key, None, "api") # letters past the cut only: the same rule
    for short in ("名" * 120, "名前", "…", "名前…#3f2a9c1b"):                     # a name that fits keeps the key it had
        assert lane.key_of(short, SID) == "session-00000000" and lane.name_key(short) is None, short
    assert lane.key_of("名前 v2", SID) == "v2" and lane.key_of("", SID) == lane.key_of(None, SID) == "session-00000000"


def test_G3_2_P358_a_secret_in_a_long_name_is_never_kept_in_part():
    """G1.9 masks first and cuts then: a secret that stands across the cut would else leave its start, which no rule
    of the mask knows any more."""
    secret = "ghp_" + "a1B2" * 9
    for before in range(70, 111):
        name = "x " * (before // 2) + "y" * (before % 2) + " " + secret + " and what it is for in the end"
        for got in (contract.kept_name(name), contract.logged_name(name)):
            assert "ghp_" not in contract.mask(got) and len(got) <= 120, (before, got)
    name = "word " * 22 + "pwd=ab"                                 # under 120, and longer once it is masked
    assert len(name) <= 120 < len(contract.mask(name)) and len(contract.logged_name(name)) <= 120
    assert "pwd=ab" not in contract.logged_name(name)


def test_G3_2_P358_a_name_the_mask_makes_longer_than_120_characters_records(home):
    """The other way to a name the log refuses: 116 characters, and 122 once its password is masked."""
    name = "word " * 22 + "pwd=ab"
    hook("session-start", source="startup", session_title=name)
    code, out, err = run("add", "--title", "Go?", "--suggested", "yes")
    assert (code, err) == (0, "") and name_of() == name, (code, out, err)
    logged = names_in_log(lane.name_key(name))
    assert len(logged) == 1 and len(logged[0]) <= 120 and "pwd=ab" not in logged[0], logged


@pytest.mark.parametrize("mine, other", [(LONG, TWIN), (MID, MID_TWIN)])
def test_G3_2_P358_two_names_that_part_after_the_cut_share_a_lane_and_it_is_said(home, mine, other):
    """One lane for both, as the key's form gives it: said to the agent at its start and to the person on the board,
    by whichever of the two looks, and while the other's session or its asks are there."""
    key = lane.name_key(mine)
    assert key == lane.name_key(other)
    note = NOTE.format(contract.kept_name(other))
    alone = hook("session-start", sid=OTHER, source="startup", session_title=other)
    assert "Another name" not in alone and run("add", "--title", "Theirs?", "--suggested", "yes", sid=OTHER)[0] == 0
    said = hook("session-start", source="startup", session_title=mine)
    assert note in said and "Theirs?" in said, said
    for board in (hook("user-prompt-submit", prompt="pb", session_title=mine), run("board")[1]):
        assert note in " ".join(board.split()), board
    back = " ".join(run("board", sid=OTHER)[1].split())            # the first of the two hears of it as well
    assert NOTE.format(contract.kept_name(mine)) in back, back
    hook("session-end", sid=OTHER)                                 # its ask still stands here under its name
    assert note in " ".join(run("board")[1].split())


def test_G3_2_P358_the_same_name_is_never_called_another(home):
    """The same name in another session, in other letters or spacing; this session's own earlier name; an ask from
    before the cut had a mark; a short name; a lane asked for by --lane."""
    old_row(KEY, LONG, sid=OTHER)
    assert run("add", "--title", "Go?", "--suggested", "yes", sid=OTHER)[0] == 0
    hook("session-start", source="startup", session_title=LONG.upper().replace(" ", "  "))
    assert "Another name" not in run("board")[1]
    asks = list(store.all_asks(KEY).values())
    store.write_json_atomic(lane.map_path(), {})
    assert lane.other_names(KEY, LONG, SID, [dict(asks[0], lane_name=LONG[:120])]) == []    # 0.1.7's own cut
    assert lane.other_names(KEY, TWIN, OTHER, asks) == []                                   # its own ask
    assert lane.other_names(KEY, TWIN, SID, asks) == [contract.kept_name(LONG)]
    assert lane.other_names("api-server", "API Server", SID, [dict(asks[0], lane_name="api, server!")]) == []
    old_row(KEY, TWIN)
    assert "Another name" in run("board")[1] and "Another name" not in run("board", "--lane", KEY)[1]


def test_G3_4_P358_a_rename_to_a_long_name_finds_its_lane(home):
    """P299's rename with a long name: typed by /rename, so the transcript has it whole and the status line noted it."""
    old_row(KEY, LONG, sid=OTHER, last_seen=contract.now_ts())
    assert run("add", "--title", "Go?", "--suggested", "yes", sid=OTHER)[0] == 0
    old_row("branched-session-branch", "Branched session (Branch)")
    line = run("status", "--plain", stdin=json.dumps({"session_id": SID, "session_name": LONG}))[1]
    assert f"1 ask waits in lane {KEY}" in line, line
    board = hook("user-prompt-submit", prompt="pb", transcript_path=transcript(home, LONG))
    row = lane.read_map()[SID]
    assert row["lane"] == KEY and is_cut(row["lane_name"], LONG) and "Go?" in board, (row, board)
    assert "shares it with 1 other running session" in " ".join(board.split()), board
    old_row("branched-session-branch", "Branched session (Branch)")
    board = " ".join(hook("user-prompt-submit", prompt="pb", session_title=TWIN).split())
    assert "one name, one lane" not in board and NOTE.format(contract.kept_name(LONG)) in board, board


def test_G3_3_P358_a_map_that_cannot_be_mended_now_stops_no_answer(home, monkeypatch):
    """The mend is one more write of the map: where it fails, the answer is recorded all the same, under the cut
    name, and the next hook mends the map."""
    old_row(KEY, LONG)
    assert run("add", "--title", "Go?", "--suggested", "yes")[0] == 0
    with store.LaneLock(None, timeout=1, path=lane.map_lock_path()):
        monkeypatch.setattr(store, "LOCK_WAIT_HOOK", 0.05)
        said = hook("user-prompt-submit", prompt="ok A1", session_title=LONG)
    assert "the operator approved A1" in said and name_of() == LONG, said
    assert is_cut(names_in_log()[-1], LONG)
    hook("notification", session_title=LONG, message="x")
    hook("user-prompt-submit", prompt="hello", session_title=LONG)
    assert is_cut(name_of(), LONG)


def test_G10_6_P358_the_status_line_keeps_the_same_name_and_writes_it_once(home):
    old_row(KEY, "Release desk: gather what is merged, read each check, write the notes")
    given = json.dumps({"session_id": SID, "session_name": LONG})
    assert run("status", "--plain", stdin=given)[0] == 0
    assert name_of() == contract.kept_name(LONG)
    assert cli._note_session_name(SID, LONG, lane.read_map()[SID]) is None      # nothing due: not noted each minute
    before = os.stat(lane.map_path()).st_mtime_ns
    assert run("status", "--plain", stdin=given)[0] == 0 and os.stat(lane.map_path()).st_mtime_ns == before


@pytest.mark.parametrize("LONG, TWIN", [(LONG, TWIN), (KANJI, KANJI + "秋")], ids=["letters", "no letter a to z"])
def test_G10_5_P358_both_wrappers_show_the_kept_count_of_a_long_name(world, monkeypatch, LONG, TWIN):  # noqa: F811
    """statusline.sh and statusline.py find the kept segment by the name as Claude Code wrote it, whole: a long name
    starts Pit Board once, then neither starts it again; its twin's segment is another."""
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", P54.SID)
    lane.resolve(P54.SID, LONG)
    assert P54.run("add", "--title", "Go?", "--suggested", "yes")[0] == 0
    text = json.dumps({"session_id": P54.SID, "session_name": LONG}, separators=(",", ":"), ensure_ascii=False)
    first = P54.until_quiet(world, text.encode())
    assert redraw(world, text.encode()) == (first, ["cat", "date"]) and b"1 ask" in first, first
    sid, name, ok = winline.cut_id_and_name(text)
    assert ok and sid == P54.SID and name == LONG
    assert winline.kept_segment(str(world["pb"]), sid, name)
    assert not winline.kept_segment(str(world["pb"]), sid, TWIN)
