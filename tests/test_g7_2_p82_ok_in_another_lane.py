"""P82 (G7.2): an "ok" or "no" with an ID the session's lane does not hold is never silent, and every line that says
an ask was approved or declined names the lane it was acted on in.

Seen 2026-11-25 in a made home, three lanes on one machine (IDs are per lane): alpha with A1 to A3, beta with A1 to
A4, gamma with A1. "ok A3" typed in a session of gamma: nothing was approved, the agent was told nothing, and the log
said "nothing"; the operator's answer was lost without a word. Typed in a session of beta, beta's own A3 was approved
and the line to the agent did not name the lane.
"""
import io
import json
import os

import pytest

from conftest import IS_ROOT, before_windows_lines, unreadable

from pitboard import cli, store

LANES = {"alpha": ("Alpha", 3), "beta": ("Beta", 4), "gamma": ("Gamma", 1)}
SIDS = {k: f"00000000-0000-4000-8000-00000000082{n}" for n, k in enumerate(LANES)}


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("PITBOARD_HOME", str(tmp_path / "pb"))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("PITBOARD_MACHINE", "studio-1")
    monkeypatch.setenv("CLAUDE_ENV_FILE", str(tmp_path / "env.sh"))
    for k in ("PITBOARD_LANE", "CLAUDE_CODE_SESSION_ID", "TMUX_PANE", "NO_COLOR", "COLUMNS"):
        monkeypatch.delenv(k, raising=False)
    for key, (name, n) in LANES.items():                       # the three lanes as seen
        assert hook(key, "session-start", source="startup") is not None
        for i in range(1, n + 1):
            assert run("add", "--lane", key, "--title", f"{name} question {i}?", "--suggested", f"yes {i}")[0] == 0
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


def hook(key, event, **more):
    obj = dict({"session_id": SIDS[key], "hook_event_name": event, "cwd": "/home/user/project",
                "session_title": LANES[key][0]}, **more)
    code, out, err = run("hook", event, stdin=json.dumps(obj))
    assert code == 0 and err == "", (code, err)
    return (json.loads(out).get("hookSpecificOutput") or {}).get("additionalContext", "") if out else ""


def typed(key, text):
    return hook(key, "user-prompt-submit", prompt=text)


def logs():
    return {k: open(store.log_path(k), "rb").read() for k in LANES}


def last_log_line(home):
    return (home / "pb" / "logs" / "pitboard.log").read_text().splitlines()[-1]


def test_G7_2_P82_an_ok_or_no_for_an_id_the_lane_does_not_hold_is_said_and_every_approval_names_its_lane(home):
    faults = []
    before = logs()
    for word in ("ok", "no"):                                  # gamma holds no A3: said, and nothing is written
        said = typed("gamma", f"{word} A3")
        want = (f'Pit Board: nothing was recorded for the operator\'s "{word} A3". '
                'No ask of this lane ("Gamma", key gamma) has the ID A3.\n'
                'An open A3 waits in: "Alpha" (key alpha); "Beta" (key beta).\n'
                "Tell the operator both, and do not act on that message here: an answer is typed in the lane it is for.")
        if said != want:
            faults.append(f"{word} A3 in gamma:\n{said}")
        if logs() != before:
            faults.append(f"{word} A3 in gamma: a lane log was written")
        if " user-prompt-submit gamma not-found A3 " not in last_log_line(home):
            faults.append(f"{word} A3 in gamma, the log: {last_log_line(home)}")

    said = typed("alpha", "ok A3")                             # alpha's own A3, and the line names the lane
    want = ('Pit Board (lane "Alpha", key alpha): the operator approved A3: "yes 3" (asked: "Alpha question 3?"). '
            "Carry them out now. When each is finished, run: pitboard done <ID>. "
            "Say in your reply which question was answered.")
    if before_windows_lines(said) != want:                     # on Windows PowerShell's line stands under it (P298)
        faults.append(f"ok A3 in alpha:\n{said}")
    now = logs()
    if now["alpha"] == before["alpha"] or (now["beta"], now["gamma"]) != (before["beta"], before["gamma"]):
        faults.append("ok A3 in alpha: not alpha's log alone was written")
    said = typed("beta", "no A3")
    if said != ('Pit Board (lane "Beta", key beta): the operator declined A3 (asked: "Beta question 3?"). '
                "Do not do them. Ask what to do instead only if you are blocked. "
                "Say in your reply which question was answered."):
        faults.append(f"no A3 in beta:\n{said}")
    then = logs()
    if then["beta"] == now["beta"] or (then["alpha"], then["gamma"]) != (now["alpha"], now["gamma"]):
        faults.append("no A3 in beta: not beta's log alone was written")

    said = typed("gamma", "ok A3")                             # no A3 is open anywhere now
    if said != ('Pit Board: nothing was recorded for the operator\'s "ok A3". '
                'No ask of this lane ("Gamma", key gamma) has the ID A3.\n'
                "No other lane on this machine holds an open A3.\n"
                "Tell the operator both, and do not act on that message here: an answer is typed in the lane it is for."):
        faults.append(f"ok A3 in gamma, none open:\n{said}")
    said = typed("gamma", "ok A1, A4")                         # one it holds and one it does not: nothing is written
    if ('for the operator\'s "ok A1, A4". No ask of this lane ("Gamma", key gamma) has the ID A4. '
            "Nothing was written, for A1 neither.\n" 'An open A4 waits in: "Beta" (key beta).\n') not in said \
            or "pitboard answer" in said:                      # and no hint leads to recording a part of it
        faults.append(f"ok A1, A4 in gamma:\n{said}")
    if logs() != then:
        faults.append("ok A1, A4 in gamma: a lane log was written")

    give_back = unreadable(store.log_path("beta"))           # a lane that cannot be read is never "none there"
    try:
        said = typed("gamma", "no A4") if not IS_ROOT else ""
    finally:
        give_back()
    if not IS_ROOT and "No other lane on this machine that could be read holds an open A4 (1 could not be read).\n" \
            not in said:
        faults.append(f"no A4 in gamma with beta unread:\n{said}")

    code, out, _ = run("ok", "A1", "--lane", "alpha")          # the command's own lines name the lane too
    if (code, out) != (0, "Approved in lane alpha: A1.\n  A1: Alpha question 1?\n"):
        faults.append(f"pitboard ok: {code}, {out!r}")
    code, out, _ = run("no", "A2", "--lane", "alpha")
    if (code, out) != (0, "Declined in lane alpha: A2.\n  A2: Alpha question 2?\n"):
        faults.append(f"pitboard no: {code}, {out!r}")
    assert not faults, "\n".join(faults)


@pytest.mark.skipif(os.name != "nt", reason="an access list closes the log there; elsewhere the test above closes it by its mode")
@pytest.mark.parametrize("word", ["ok", "no"])
def test_G7_2_P226_on_windows_a_lane_log_its_access_list_closes_is_said_as_could_not_be_read(home, word):
    """P226: by a real read, never os.access, which reads no access list: the hook's ok and no, the board, the page."""
    give_back = unreadable(store.log_path("beta"))
    try:
        assert os.access(store.log_path("beta"), os.R_OK)     # the control: os.access says it can be read
        said = typed("gamma", f"{word} A4")
        code, board, err = run("list", "--all-lanes")
        paged = run("page")
        with open(home / "pb" / "views" / "asks.html", encoding="utf-8") as f:
            page = f.read()
    finally:
        give_back()
    assert "that could be read holds an open A4 (1 could not be read).\n" in said, said
    assert "could not be read" in board + err, (code, board, err)
    assert "could not be read" in page, (paged, page[:3000])
