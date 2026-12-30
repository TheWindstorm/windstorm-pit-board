"""P107 (G2.10): a config.json that is there and cannot be read is never taken for an empty one in silence.
`pitboard version` says in one line that it could not be read and that the defaults are in use; setup's plan says the
same in place of "keep"; neither writes over the file. The commands go on with the defaults, so an ask is never lost
to a config fault. A config that is not there is still the defaults, with no line."""
import io
import json
import os

import pytest

from claude_list import listed_for_the_account
from conftest import IS_ROOT, native, shut

from pitboard import cli

SAID = "could not be read"


@pytest.fixture
def made(tmp_path, monkeypatch):
    home = tmp_path / "home"
    (home / ".claude").mkdir(parents=True)
    listed_for_the_account(home / ".claude")          # P63 (c): Pit Board installed, as on the README's road
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("PITBOARD_MACHINE", "studio-1")
    for k in ("PITBOARD_HOME", "PITBOARD_LANE", "PITBOARD_TZ", "CLAUDE_CODE_SESSION_ID", "NO_COLOR"):
        monkeypatch.delenv(k, raising=False)
    old = os.umask(0)
    os.umask(old | 0o022)                    # as the launcher sets it before any command
    assert run("setup", "--minimal", "--apply")[0] == 0
    cfg = home / ".pitboard" / "config.json"
    d = json.loads(cfg.read_text())
    d["display_tz"] = "Pacific/Auckland"                   # the person's own setting, which a silent default would drop
    cfg.write_text(json.dumps(d, indent=2) + "\n")
    yield home, cfg
    os.umask(old)


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    return cli.main(list(argv), stdout=out, stderr=err), out.getvalue(), err.getvalue()


def of_config(out):
    """`version`'s lines on config.json itself. A zone this Python has no list for, and a folder above that another
    account owns (CI's Windows has both), are said on lines of their own, in some of the same words."""
    return [ln for ln in out.splitlines() if ln.startswith("config file")]


def piped(monkeypatch, obj, *argv):
    """A run as Claude Code makes it: one JSON object on the standard input."""
    monkeypatch.setattr(cli.sys, "stdin", io.StringIO(json.dumps(obj)))
    return run(*argv)


@pytest.mark.parametrize("fault", ["not JSON", "no read permission", "not an object"])
def test_G2_10_P107_a_config_that_cannot_be_read_is_said_and_never_written_over(made, fault, monkeypatch):
    home, cfg = made
    if fault == "no read permission" and IS_ROOT:
        pytest.skip("root reads a file with mode 000")
    rc, out, _ = run("version")
    assert rc == 0 and of_config(out) == [], out                                     # a config that is read: no line
    opened = None
    if fault == "not JSON":
        cfg.write_text(cfg.read_text()[:25])
    elif fault == "not an object":
        cfg.write_text('["display_tz"]\n')
    else:
        opened = shut(cfg)
    try:
        before = (os.stat(cfg).st_mode & 0o777, os.stat(cfg).st_size, os.stat(cfg).st_mtime_ns)
        rc, out, err = run("version")
        assert rc == 0, err
        lines = [ln for ln in out.splitlines() if ln.startswith("config file: ")]
        assert len(lines) == 1 and SAID in lines[0] and lines[0].endswith("the defaults are in use"), out
        assert native("~/.pitboard/config.json") in lines[0]
        rc, plan, err = run("setup", "--minimal")
        assert rc == 0, err
        at = plan.splitlines().index(next(ln for ln in plan.splitlines() if "config file: " in ln))
        said = plan.splitlines()[at + 1]
        assert SAID in said and "the defaults are in use" in said and "keep (already there)" not in plan, plan
        rc, out, err = run("setup", "--minimal", "--apply")
        assert rc == 0, err
        rc, out, err = run("add", "--lane", "api", "--title", "is an ask kept with a config that cannot be read?",
                           "--suggested", "yes")
        assert rc == 0 and "A1 recorded" in out, (out, err)         # an ask is never lost to a config fault
        # the hooks and the status line go on with the defaults, and none of them adds a line about the config
        of = {"session_id": "00000000-0000-4000-8000-000000000107", "session_title": "Api", "cwd": str(home)}
        rc, out, err = piped(monkeypatch, {**of, "hook_event_name": "SessionStart", "source": "startup"},
                             "hook", "session-start")
        assert rc == 0 and "A1" in out and "config file" not in out and SAID not in out, (out, err)
        for _ in range(2):                                           # every prompt, not only the first
            rc, out, err = piped(monkeypatch, {**of, "hook_event_name": "UserPromptSubmit",
                                               "prompt": "go on with the tests"}, "hook", "user-prompt-submit")
            assert (rc, out, err) == (0, "", "")
            rc, out, err = piped(monkeypatch, {}, "status", "--lane", "api", "--plain")
            assert (rc, err) == (0, "") and out.endswith(" 1 ask (word) · oldest under 1 min") and "\n" not in out, out
        assert (os.stat(cfg).st_mode & 0o777, os.stat(cfg).st_size, os.stat(cfg).st_mtime_ns) == before
    finally:
        if opened:
            opened()
    os.remove(cfg)                                                   # a config that is not there: the defaults, no line
    rc, out, _ = run("version")
    assert rc == 0 and of_config(out) == [], out
