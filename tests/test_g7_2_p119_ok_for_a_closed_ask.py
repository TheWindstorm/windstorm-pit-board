"""P119 (G7.2): an "ok" or "no" for an ask of the session's lane that cannot take it is never silent.

Seen 2026-11-25 in made homes: "ok A3" and "no A3" for a done ask, the same for a withdrawn one, and "no A1" typed
after the operator's own "ok A1" each wrote nothing, told the agent nothing, and left the log line "nothing". Each
refusal is the tool's own rule; none said that the board does not hold the message. And "ok all" said nothing of an
open ask it left because it has no suggested answer.
"""
import io
import json

import pytest

from conftest import before_windows_lines
from pitboard import cli, leave, store

SID = "00000000-0000-4000-8000-000000000119"
KEY, NAME = "api-server", "API Server"
WHERE = f'Pit Board (lane "{NAME}", key {KEY})'
TELL = "Tell the operator that the board does not hold that message."


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("PITBOARD_HOME", str(tmp_path / "pb"))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("PITBOARD_MACHINE", "studio-1")
    monkeypatch.setenv("CLAUDE_ENV_FILE", str(tmp_path / "env.sh"))
    for k in ("PITBOARD_LANE", "CLAUDE_CODE_SESSION_ID", "TMUX_PANE", "NO_COLOR", "COLUMNS"):
        monkeypatch.delenv(k, raising=False)
    hook("session-start", source="startup")
    return tmp_path


def run(*argv, stdin=""):
    out, err = io.StringIO(), io.StringIO()
    real = cli.sys.stdin
    cli.sys.stdin = io.StringIO(stdin)
    try:
        code = cli.main(list(argv), stdout=out, stderr=err)
    finally:
        cli.sys.stdin = real
    assert code == 0 and err.getvalue() == "", (argv, code, err.getvalue())
    return out.getvalue()


def hook(event, **more):
    obj = dict({"session_id": SID, "hook_event_name": event, "cwd": "/home/user/project", "session_title": NAME}, **more)
    out = run("hook", event, stdin=json.dumps(obj))
    return (json.loads(out).get("hookSpecificOutput") or {}).get("additionalContext", "") if out else ""


def add(title, suggested="yes", **kw):
    args = ["add", "--lane", KEY, "--title", title]
    args += (["--kind", "hand", "--step", "Plug it in", "--yours", "device"] if suggested is None
             else ["--suggested", suggested])
    run(*args)


def last_log(home):
    return (home / "pb" / "logs" / "pitboard.log").read_text().splitlines()[-1]


def test_G7_2_P119_an_ok_or_no_for_an_ask_that_cannot_take_it_is_said_with_the_reason(home, monkeypatch):
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", SID)           # the lane's own commands: none is told back (P338)
    add("Merge now?", "merge now")                              # A1
    add("Second?")                                              # A2, withdrawn below
    add("Third?")                                               # A3, done below
    add("Plug in the phone", None)                              # A4, a hand item: no suggested answer
    run("withdraw", "A2", "--lane", KEY, "--reason", "not needed")
    run("done", "A3", "--lane", KEY)
    faults = []

    def typed(text, want, logged):
        before = open(store.log_path(KEY), "rb").read()
        said = hook("user-prompt-submit", prompt=text)
        if leave.TYPED.search(want):                            # on Windows PowerShell's lines follow: test_G7_7_P298_the_hooks_lines_carry_it_and_the_note_has_it_once
            said = before_windows_lines(said)
        if said != want:
            faults.append(f"{text!r}:\n{said}")
        if open(store.log_path(KEY), "rb").read() != before:
            faults.append(f"{text!r}: the lane log was written")
        if f" user-prompt-submit {KEY} {logged} " not in last_log(home):
            faults.append(f"{text!r}, the log: {last_log(home)}")

    for word in ("ok", "no"):
        typed(f"{word} A3", f'{WHERE}: nothing was recorded for the operator\'s "{word} A3": A3 is done. {TELL}',
              "refused A3:done")
        typed(f"{word} A2", f'{WHERE}: nothing was recorded for the operator\'s "{word} A2": A2 is withdrawn. {TELL}',
              "refused A2:withdrawn")
    typed("ok A1, A3", f'{WHERE}: nothing was recorded for the operator\'s "ok A1, A3": A3 is done. '
          f"Nothing was written, for A1 neither. {TELL}", "refused A3:done")

    assert hook("user-prompt-submit", prompt="ok A1").startswith(
        f'{WHERE}: the operator approved A1: "merge now" (asked: "Merge now?").')
    change = ('To change it: pitboard reopen A1, then pitboard answer A1 --by operator --answer "<the operator\'s '
              'words>".')
    typed("no A1", f'{WHERE}: nothing was recorded for the operator\'s "no A1": A1 already holds the operator\'s '
          f'answer, "merge now", and the board still holds it. {TELL} {change}', "refused A1:answered")
    typed("ok A1", f'{WHERE}: nothing was recorded for the operator\'s "ok A1": A1 already holds the operator\'s '
          f'answer, "merge now", and the board still holds it. {TELL} {change}', "refused A1:answered")

    add("Fifth?", "go")                                         # A5
    said = hook("user-prompt-submit", prompt="ok all")          # A5 approved; A4 is left, and named
    said = before_windows_lines(said)                           # it names `pitboard done`: test_G7_7_P298_the_hooks_lines_carry_it_and_the_note_has_it_once
    if said != (f'{WHERE}: the operator approved A5: "go" (asked: "Fifth?"). Carry them out now. When each is finished, run: '
                "pitboard done <ID>. Say in your reply which question was answered.\n"
                f'{WHERE}: "ok all" left A4 open: it has no suggested answer to approve. Tell the operator it still '
                "waits."):
        faults.append(f"ok all:\n{said}")
    said = hook("user-prompt-submit", prompt="approve all")     # nothing to approve: A4 is still named
    if said != (f'{WHERE}: "approve all" left A4 open: it has no suggested answer to approve. Tell the operator it '
                "still waits."):
        faults.append(f"approve all with nothing to approve:\n{said}")
    assert not faults, "\n".join(faults)
