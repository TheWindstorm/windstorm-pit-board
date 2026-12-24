"""P34 (G2.1): a home that Pit Board makes is 700, whichever command or hook writes first; a home that already exists
with another mode is named in setup's plan and its mode is left as it is."""
import io
import json
import os
import stat

import pytest

from conftest import NOT_ON_WINDOWS_MODE
from pitboard import cli, launch as L

SID = "00000000-0000-4000-8000-000000000034"


@pytest.fixture
def world(tmp_path, monkeypatch):
    """A fake HOME whose plugin cache holds a runnable 0.1.0 that the plugin list names, and NO Pit Board home yet."""
    home, pb = tmp_path / "home", tmp_path / "pb"
    f = home / ".claude" / "plugins" / "cache" / "mk" / L.PLUGIN / "0.1.0"
    (f / "pitboard").mkdir(parents=True)
    (f / "pitboard" / "cli.py").write_text("def main():\n    return 0\n")
    (home / ".claude" / "plugins" / "installed_plugins.json").write_text(json.dumps({"version": 2, "plugins": {
        f"{L.PLUGIN}@mk": [{"scope": "user", "installPath": str(f), "version": "0.1.0"}]}}))
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("PITBOARD_HOME", str(pb))
    monkeypatch.setenv("PITBOARD_MACHINE", "studio-1")
    monkeypatch.setenv("CLAUDE_ENV_FILE", str(tmp_path / "env.sh"))
    for k in ("PITBOARD_LANE", "CLAUDE_CODE_SESSION_ID", "TMUX_PANE", "PITBOARD_SELF_UPDATE"):
        monkeypatch.delenv(k, raising=False)
    return home, pb


def run(*argv, stdin=""):
    out, err = io.StringIO(), io.StringIO()
    real = cli.sys.stdin
    cli.sys.stdin = io.StringIO(stdin)
    try:
        code = cli.main(list(argv), stdout=out, stderr=err)
    finally:
        cli.sys.stdin = real
    return code, out.getvalue(), err.getvalue()


def _hook(name):
    return ("hook", name), json.dumps({"session_id": SID, "hook_event_name": name, "cwd": "/home/user/project",
                                       "source": "startup", "prompt": "hello",
                                       "transcript_path": "/home/user/.claude/projects/x/" + SID + ".jsonl"})


FIRST = {
    "self-update --pin": (("self-update", "--pin", "0.1.0"), ""),
    "add": (("add", "--lane", "api", "--title", "Merge now?", "--suggested", "yes"), ""),
    "list": (("list", "--lane", "api"), ""),
    "status": (("status",), json.dumps({"session_id": SID, "session_name": "API Server", "cwd": "/home/user/project"})),
    "setup": (("setup", "--minimal", "--apply"), ""),
    "hook session-start": _hook("session-start"),
    "hook user-prompt-submit": _hook("user-prompt-submit"),
    "hook stop": _hook("stop"),
    "hook cwd-changed": _hook("cwd-changed"),
}


@NOT_ON_WINDOWS_MODE
@pytest.mark.parametrize("first", sorted(FIRST))
def test_G2_1_P34_a_home_pit_board_makes_is_700_whichever_command_or_hook_writes_first(world, first):
    """Seen 2026-11-25 on the 0.1.3 release head: `pitboard self-update --pin` as the very first Pit Board command made
    the home 755 and update/ 755 under umask 002. Each command and hook here is the first to write into no home at
    all, under umask 002: when it leaves a home, the home is 700, and so is every folder it made straight under it
    that holds the person's own (update, lanes, state, logs)."""
    home, pb = world
    argv, stdin = FIRST[first]
    old = os.umask(0o002)
    try:
        code, out, err = run(*argv, stdin=stdin)
    finally:
        os.umask(old)
    assert code == (3 if first == "list" else 0), (out, err)    # P337: into no home there is no lane api to list
    if first not in ("list", "status"):                        # those two may write nothing into no home
        assert pb.is_dir(), (first, out, err)
    if pb.exists():
        assert stat.S_IMODE(pb.stat().st_mode) == 0o700, oct(pb.stat().st_mode)
        for sub in ("update", "lanes", "state", "logs"):
            if (pb / sub).exists():
                assert stat.S_IMODE((pb / sub).stat().st_mode) == 0o700, (sub, oct((pb / sub).stat().st_mode))


@NOT_ON_WINDOWS_MODE
def test_G2_1_P34_a_home_that_is_there_with_another_mode_is_named_in_the_plan_and_left_so(world):
    """A home made by something else at mode 755: setup's plan names the home and its mode, and after --apply the
    mode is still 755. A home of mode 700 gets no such line."""
    home, pb = world
    pb.mkdir()
    os.chmod(pb, 0o755)
    code, out, err = run("setup", "--minimal")
    said = [ln for ln in out.splitlines() if "mode 755" in ln]
    assert code == 0 and len(said) == 1 and "700" in said[0] and "left as it is" in said[0], out
    assert run("setup", "--minimal", "--apply")[0] == 0
    assert stat.S_IMODE(pb.stat().st_mode) == 0o755
    os.chmod(pb, 0o700)
    code, out, err = run("setup", "--minimal")
    assert code == 0 and "mode 7" not in out, out
