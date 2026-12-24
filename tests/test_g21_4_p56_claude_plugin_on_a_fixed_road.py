"""P56 (#156, G21.4), the second part: Claude Code's own `claude plugin` runs in the person's own environment, on a
road Pit Board fixes.

The person's environment is handed to `claude plugin` whole (the first part's test). What Pit Board fixes around it:
  - the program: `claude` by its full path, found once on the person's PATH, and named in the plan;
  - the config folder: the one whose plugin list Pit Board reads. Where the environment names another
    (CLAUDE_CONFIG_DIR), `claude plugin` would act on a list Pit Board does not read, so it is not run, and that is said;
  - the working folder: the folder the call is for;
  - after it runs, Pit Board reads the plugin list (C13) and goes on only on "as set": "not as set" and "could not be
    read" are said, and nothing is done on them.
"""
import io
import json
import os
import shutil

import pytest

import winform as W
from conftest import NO_CLAUDE_PATH, stand_in_claude
from pitboard import cli
from pitboard import folder as F
from pitboard import leave

PLUGIN = "windstorm-pit-board@thewindstorm"
ENDS_0 = "#!/usr/bin/env python3\n"          # a claude that does nothing and ends 0


def fresh():
    """Each test is a run of its own: what the last one found is not kept."""
    getattr(leave, "_FOUND", {}).clear()


@pytest.fixture
def world(tmp_path, monkeypatch):
    home, lane, bindir = tmp_path / "home", tmp_path / "work" / "lane", tmp_path / "bin"
    (home / ".claude" / "plugins").mkdir(parents=True)
    lane.mkdir(parents=True)
    bindir.mkdir()
    stand_in_claude(bindir, ENDS_0)
    monkeypatch.setenv("PATH", f"{bindir}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.delenv("PITBOARD_HOME", raising=False)
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    monkeypatch.setattr(F, "sessions_in", lambda folder, ps_lines=None, cwd_of=None: [])
    return home, lane, bindir


def shown(bindir):
    """The program the plan names, by its path, as the plan writes it: on Windows the file `claude` leads to there
    (claude.cmd, its ending as PATHEXT has it), in quotes."""
    if os.name != "nt":
        return str(bindir / "claude")
    found = shutil.which("claude", path=str(bindir))
    assert found and os.path.normcase(found) == os.path.normcase(str(bindir / "claude.cmd")), found
    return f"'{found}'"


class Run:
    """A stand-in for subprocess.run: records each call; `lists` says what Claude Code's plugin list holds after."""

    def __init__(self, home, lists="as set", code=0):
        self.home, self.lists, self.code, self.calls = home, lists, code, []

    def __call__(self, argv, cwd=None, env=None, **kw):
        self.calls.append((list(argv), cwd))
        reg = self.home / ".claude" / "plugins" / "installed_plugins.json"
        if argv[1:3] == ["plugin", "install"] and self.lists == "as set":
            reg.write_text(json.dumps({"version": 2, "plugins": {argv[3]: [
                {"scope": "local", "projectPath": cwd, "version": "0.1.5"}]}}))
        elif argv[1:3] == ["plugin", "install"] and self.lists == "unreadable":
            reg.write_text("{not json")

        class R:
            returncode, stdout, stderr = self.code, "", ""
        return R()


def test_G21_4_P56_claude_runs_by_its_full_path_found_once_in_the_folder_it_is_for(world, monkeypatch):
    home, lane, bindir = world
    looked = []
    real, real_on_path = shutil.which, leave.on_path
    # P294: claude is looked for through leave's own on_path on every system (shutil.which inside it off Windows,
    # the PATH's rooted folders with PATHEXT on Windows), so the count is read there
    monkeypatch.setattr(leave, "on_path", lambda *a, **k: looked.append(a) or real_on_path(*a, **k))
    fresh()
    run = Run(home)
    leave.claude(["plugin", "list"], str(lane), run=run)
    F._claude(["plugin", "list"], str(lane), run=run)
    assert [a for a, _ in run.calls] == [[real("claude", path=str(bindir)), "plugin", "list"]] * 2
    assert [c for _, c in run.calls] == [str(lane)] * 2
    assert len([a for a in looked if a[:1] == ("claude",)]) == 1


def test_G21_4_P56_no_claude_on_the_path_is_said_and_nothing_is_started(world, monkeypatch):
    home, lane, _ = world
    monkeypatch.setenv("PATH", NO_CLAUDE_PATH)
    fresh()
    run = Run(home)
    assert leave.claude(["plugin", "list"], str(lane), run=run) == (False, "the claude command is not on the PATH",
                                                                    True)
    assert F._claude(["plugin", "list"], str(lane), run=run) == (False, "the claude command is not on the PATH")
    assert run.calls == []


def test_G21_4_P56_the_plan_names_the_claude_it_will_run(world):
    home, lane, bindir = world
    fresh()
    text = "\n".join(F.plan(str(lane)))
    assert f"{shown(bindir)} plugin install --scope local" in text


def test_G21_4_P56_the_plan_says_when_there_is_no_claude_to_run(world, monkeypatch):
    home, lane, _ = world
    monkeypatch.setenv("PATH", NO_CLAUDE_PATH)
    fresh()
    text = "\n".join(F.plan(str(lane)))
    assert "the claude command is not on the PATH" in text


@pytest.mark.parametrize("step", ["plan", "apply"])
def test_G21_4_P56_another_config_folder_stops_setup_for_a_folder_before_anything_changes(world, monkeypatch, step):
    home, lane, _ = world
    other = home / "other-claude"
    other.mkdir()
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(other))
    fresh()
    run = Run(home)
    with pytest.raises(F.Refused) as e:
        F.plan(str(lane)) if step == "plan" else F.apply(str(lane), run=run)
    said = str(e.value)
    assert "CLAUDE_CONFIG_DIR" in said and "other-claude" in said and said.endswith("Nothing changed.")
    assert "Pit Board does not work there in this version" in said, said
    assert [t.endswith("There is no step for Pit Board to name.") for t in e.value.tell] == [True], e.value.tell
    assert max(len(ln) for ln in said.replace(str(home), "~").splitlines()) <= 100, said   # G6.8: no line is cut
    assert run.calls == [] and not (lane / ".claude").exists() and not (home / ".pitboard").exists()


@pytest.mark.parametrize("named", ["the same folder", "nothing"])
def test_G21_4_P56_the_same_config_folder_named_is_no_other(world, monkeypatch, named):
    home, lane, _ = world
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(home / ".claude") + os.sep if named == "the same folder" else "")
    fresh()
    run = Run(home)
    assert leave.claude(["plugin", "list"], str(lane), run=run)[0] and len(run.calls) == 1


def test_G21_4_P56_claude_is_never_run_where_its_config_folder_is_not_the_one_read(world, monkeypatch):
    home, lane, _ = world
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(home / "other-claude"))
    fresh()
    run = Run(home)
    ok, why, _ = leave.claude(["plugin", "uninstall", PLUGIN, "--scope", "local"], str(lane), run=run)
    assert not ok and "CLAUDE_CONFIG_DIR" in why and run.calls == []
    ok, why = F._claude(["plugin", "install", PLUGIN, "--scope", "local"], str(lane), run=run)
    assert not ok and "CLAUDE_CONFIG_DIR" in why and run.calls == []


@pytest.mark.parametrize("lists", ["not as set", "unreadable"])
def test_G21_4_P56_an_install_not_read_back_as_set_goes_no_further(world, lists):
    home, lane, _ = world
    fresh()
    run = Run(home, lists=lists)
    with pytest.raises(RuntimeError) as e:
        F.apply(str(lane), run=run)
    said = str(e.value)
    assert ("does not name it for this folder" if lists == "not as set" else "could not be read") in said, said
    if lists == "unreadable":                         # P106's own words for that list
        assert "Setup cannot tell whether the plugin is installed for this folder." in said
    assert len("pitboard: setup --folder: " + said.splitlines()[0] + "; undone") <= 100   # as the command prints it
    ls = lane / ".claude" / "settings.local.json"
    assert not ls.exists() or "statusLine" not in json.loads(ls.read_text() or "{}")


@pytest.mark.parametrize("lists", ["not as set", "unreadable"])
def test_G21_4_P56_setup_for_a_folder_whose_install_is_not_read_back_says_it_and_its_one_step(world, lists):
    """Through the command, with a claude that ends 0: one that leaves the list as it was, one that leaves it not
    readable. Undone and put back, and, where the list was read and does not name it, the person's own read of
    what Claude Code did as the one step: the list command, last on its line, no value of the person's in it."""
    home, lane, bindir = world
    if lists == "unreadable":
        stand_in_claude(bindir, ENDS_0 + f"open({str(home / '.claude' / 'plugins' / 'installed_plugins.json')!r}, 'w').write('{{not json')\n")
    fresh()
    out, err = io.StringIO(), io.StringIO()
    code = cli.main(["setup", "--folder", str(lane), "--apply"], stdout=out, stderr=err)
    text = err.getvalue()
    assert code == 6 and "; undone" in text.splitlines()[0] and "…" not in text, text   # G6.8: nothing is cut
    assert not (lane / ".claude" / "settings.local.json").exists() and not (lane / ".claude" / F.RECORD).exists()
    if lists == "unreadable":
        assert "Setup cannot tell whether the plugin is installed for this folder." in text
        assert "could not be read after it. Put right what stops that, then run setup for that folder once more." in (
            " ".join(text.split())), text                               # P391: its step
    else:
        assert text.rstrip().splitlines()[-1] == "    claude plugin list", text
        block = text[text.index("tell the person 1 of 1"):]
        assert str(home) not in block and str(lane) not in block and "~" not in block, block


def test_G21_4_P56_an_install_read_back_as_set_goes_on(world):
    home, lane, _ = world
    fresh()
    run = Run(home)
    F.apply(str(lane), run=run)
    assert "statusLine" in json.loads((lane / ".claude" / "settings.local.json").read_text())


# ---------------------------------------------------------------- uninstall: the same road

def set_up(world):
    home, lane, _ = world
    fresh()
    F.apply(str(lane), run=Run(home))
    return home, lane


def rows(census):
    return [f"{st}: {w} ({y})" for st, w, y in census.rows]


@pytest.mark.parametrize("apply", [False, True], ids=["plan", "apply"])
def test_G21_4_P56_uninstall_of_a_folder_under_another_config_folder_runs_no_claude_and_says_why(world, monkeypatch,
                                                                                                 apply):
    home, lane = set_up(world)
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(home / "other-claude"))
    run, census = Run(home), leave.Census(apply)
    leave.folder_undo(str(lane), run=run, census=census, apply=apply)
    kept = [r for r in rows(census) if r.startswith("kept: plugin ")]
    # P169: the line runs claude without CLAUDE_CONFIG_DIR (its run in each shell: test_g18_1_p169_...)
    by_hand = ("In PowerShell:\n$pitboardKept = $env:CLAUDE_CONFIG_DIR; try { Remove-Item Env:CLAUDE_CONFIG_DIR; "
               if os.name == "nt" else "cd ")
    assert run.calls == [] and len(kept) == 1 and "run it yourself:\n" + by_hand in kept[0], rows(census)
    if os.name != "nt":
        assert f"&& env -u CLAUDE_CONFIG_DIR claude plugin uninstall {PLUGIN} --scope local" in kept[0], kept
    assert "CLAUDE_CONFIG_DIR" in " ".join(rows(census)) and "failed" not in " ".join(rows(census))
    if apply:                                         # the folder's settings still go back (there were none)
        assert not (lane / ".claude" / "settings.local.json").exists()


def test_G21_4_P56_uninstalls_plan_names_the_claude_it_will_run(world):
    home, lane = set_up(world)
    _, _, bindir = world
    census = leave.Census(False)
    leave.folder_undo(str(lane), run=Run(home), census=census, apply=False)
    assert any(f"{shown(bindir)} plugin uninstall {PLUGIN} --scope local there" in r for r in rows(census)), \
        rows(census)


@pytest.mark.parametrize("apply", [False, True], ids=["plan", "apply"])
def test_G21_4_P56_the_whole_uninstall_under_another_config_folder_runs_no_claude(world, monkeypatch, apply):
    home, lane, bindir = world
    (home / ".claude" / "plugins" / "installed_plugins.json").write_text(json.dumps(
        {"version": 2, "plugins": {PLUGIN: [{"scope": "user", "version": "0.1.5", "installPath": "/x"}]}}))
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(home / "other-claude"))
    fresh()
    run = Run(home)
    _, _, census, _ = leave.uninstall(apply=apply, run=run)
    kept = [r for r in rows(census) if r.startswith(f"kept: plugin {PLUGIN} (user scope)")]
    assert run.calls == [] and len(kept) == 1 and "CLAUDE_CONFIG_DIR" in kept[0], rows(census)
    assert (f"run it yourself:\nenv -u CLAUDE_CONFIG_DIR claude plugin uninstall {PLUGIN} --scope user" in kept[0]
            if os.name != "nt" else "Remove-Item Env:CLAUDE_CONFIG_DIR" in kept[0]), kept    # P169


def test_G21_4_P56_the_whole_uninstalls_plan_names_the_claude_it_will_run(world):
    home, lane, bindir = world
    (home / ".claude" / "plugins" / "installed_plugins.json").write_text(json.dumps(
        {"version": 2, "plugins": {PLUGIN: [{"scope": "user", "version": "0.1.5", "installPath": "/x"}]}}))
    fresh()
    _, _, census, _ = leave.uninstall(apply=False, run=Run(home))
    assert f"would go: plugin {PLUGIN} (user scope) ({shown(bindir)} plugin uninstall {PLUGIN} --scope user)" \
        in rows(census), rows(census)


@pytest.mark.parametrize("lists", ["not as set", "unreadable"])
@pytest.mark.parametrize("road", ["the folder", "the whole"])
def test_G21_4_P56_an_uninstall_not_read_back_as_gone_is_never_said_gone_and_names_its_step(world, road, lists):
    """A claude that ends 0 and leaves its list naming the install, and one that leaves it not readable."""
    home, lane, bindir = world
    if road == "the folder":
        set_up(world)
    else:
        (home / ".claude" / "plugins" / "installed_plugins.json").write_text(json.dumps(
            {"version": 2, "plugins": {PLUGIN: [{"scope": "user", "version": "0.1.5", "installPath": "/x"}]}}))
        fresh()
    reg, calls = home / ".claude" / "plugins" / "installed_plugins.json", []

    def run(argv, cwd=None, env=None, **kw):
        calls.append(list(argv))
        if lists == "unreadable":
            reg.write_text("{not json")

        class R:
            returncode, stdout, stderr = 0, "", ""
        return R()

    census = leave.Census(True)
    if road == "the folder":
        leave.folder_undo(str(lane), run=run, census=census, apply=True)
        what, step = f"plugin {PLUGIN} in {lane}", f"cd {lane} && claude plugin uninstall {PLUGIN} --scope local"
        cmds = [["pushd", str(lane)], ["claude", "plugin", "uninstall", PLUGIN, "--scope", "local"]]
    else:
        _, _, census, _ = leave.uninstall(apply=True, run=run)
        what, step = f"plugin {PLUGIN} (user scope)", f"claude plugin uninstall {PLUGIN} --scope user"
        cmds = [["claude", "plugin", "uninstall", PLUGIN, "--scope", "user"]]
    if os.name == "nt":                                 # P184, P216: the step in each shell's form, pushd for a folder
        step = W.said(cmds)
    got = rows(census)
    assert calls == [[shutil.which("claude", path=str(bindir))] + step.split(" && ")[-1].split()[1:]
                     ] * (2 if (road, lists) == ("the folder", "not as set") else 1), calls    # P166: once more
    kept = [r for r in got if r.startswith(f"kept: {what} (")]
    assert len(kept) == 1 and not any(r.startswith(f"gone: {what}") for r in got), got
    if lists == "unreadable":
        assert "could not be read" in kept[0] and "Pit Board cannot say that it is gone" in kept[0], kept
    else:
        # P251: the block says the step once; the row keeps it for a run whose block does not hold it
        why = "its plugin list still names it; "
        assert kept[0].endswith(f"{why}{leave.BLOCK_HOLDS})"), kept
        assert [w for w, _, full, _ in census.points if w == what and full.endswith(f"{why}run it yourself:\n{step}")]
    assert census.code == leave.INCOMPLETE
