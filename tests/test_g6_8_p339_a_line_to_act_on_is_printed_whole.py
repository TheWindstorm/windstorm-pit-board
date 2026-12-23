"""P339 (G6.8), with P153 and P157 (G18.1): a line that stops a command, or that the person or the agent must act on,
is printed whole; a view may still cut a line with the mark.

Seen 2026-12-20 on Linux, in the release gate's own run of a test under a long temp folder: `pitboard add`'s line
naming the lane's log was cut at 100 columns partway through the file's name. Read in the code the same night: every
message the CLI prints passes through one function that cuts any line over 100 columns (cli.fit). With a lane key of
64 characters, `pitboard add`'s line and the step it hands are cut at 100 columns, on the release head of 0.1.6 too.
P153 (seen 2026-11-30 on a Mac runner, whose temp folder is long): the line of setup's plan for one folder that names
the record file was cut. P157: a line that shows a command a person could type was cut where the home is long.

The maintainer's rulings, 2026-12-21: every stop, need-you or step line is wrapped by whole words, never cut with the
mark; a path or a name longer than the width is printed whole and the terminal wraps it. A command to type is printed
whole and never wrapped (P254). A view (the board, the list) may still cut a line. The lines are read here under a
home folder and a lane key at their longest, and every character of each path, name and command is looked for.
"""
import errno
import io
import json
import os
import re
from datetime import datetime, timedelta, timezone

import pytest

from conftest import IS_ROOT, NO_CLAUDE_PATH, claude_code_shell, with_python
from pitboard import cli, contract, launch, store

ON_WINDOWS = os.name == "nt"
NO_MODE_HERE = "a folder's mode does not stop this account reading it here (Windows, or root)"
KEY = "k" * 64                                  # the longest lane key there is (lane.key_of keeps 64)
LONG = "pb-" + "h" * 90                         # a home whose own path alone is longer than the width
TITLE = "Should the release wait for the long run of the whole suite on every system we have? " + "x" * 30


@pytest.fixture
def home(tmp_path, monkeypatch):
    user, pb = tmp_path / "user", tmp_path / LONG
    (user / ".claude").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(user))
    monkeypatch.setenv("USERPROFILE", str(user))
    monkeypatch.setenv("PITBOARD_HOME", str(pb))
    for k in ("PITBOARD_LANE", "CLAUDE_CODE_SESSION_ID", "TMUX_PANE", "NO_COLOR", "CLAUDE_CONFIG_DIR", "COLUMNS",
              "PITBOARD_HUB_URL"):
        monkeypatch.delenv(k, raising=False)
    return pb


def run(*argv):
    out = io.StringIO()
    real = cli.sys.stdin
    cli.sys.stdin = io.StringIO("")
    try:
        code = cli.main(list(argv), stdout=out, stderr=out)
    finally:
        cli.sys.stdin = real
    return code, out.getvalue()


def cut_lines(said):
    return [ln for ln in said.split("\n") if ln.rstrip().endswith(contract.CUT_MARK)]


def folded(said):
    """What was printed, with each line break and the indent of the line after it read as one space: the words of a
    sentence wrapped by whole words, and nothing more (a doubled space or a dropped word is still not them)."""
    return re.sub(r"\n *", " ", said)


def faults(said, *whole, words=()):
    """Each piece in `whole` is printed unbroken (a path, a name or a command: never split across lines, never cut);
    each piece in `words` is prose, printed whole by words: it may be broken at a space, never cut, never short of a
    word. No line of a stop or a step ends with the cut mark."""
    out = [f"not printed whole: {w!r}" for w in whole if w not in said]
    out += [f"not said whole by words: {w!r}" for w in words if w not in folded(said)]
    return out + [f"cut with the mark: {ln!r}" for ln in cut_lines(said)]


def an_ask(key=KEY, title="Merge it now?"):
    code, said = run("add", "--lane", key, "--title", title, "--suggested", "yes")
    assert code == 0, said
    return said


def short(path):
    from pitboard import lane
    return lane._short(str(path))


# ---------------------------------------------------------------- the cases

def any_stop_from_the_one_place_a_stop_is_printed(home, monkeypatch):
    """Every stop (cli.Fail) becomes output in one place; a long path in it is printed whole there (P339)."""
    where = str(home / "lanes" / ("a-file-with-a-long-name-" + "n" * 60 + ".jsonl"))

    def stop(args):
        raise cli.Fail(3, f"pitboard: the lane could not be read here: {where}. Give your user read on it, then "
                          "run the same command again.")
    an_ask()
    monkeypatch.setitem(cli.COMMANDS, "board", stop)
    code, said = run("board", "--lane", KEY)
    return code == 3, said, faults(said, where, words=("then run the same command again.",))


def a_command_that_is_not_one_names_every_command(home, monkeypatch):
    """Bad usage (exit 2) lists the commands there are: the list is what to type next (P339)."""
    code, said = run("no-such-command")
    names = sorted(cli.parser()._subparsers._group_actions[0].choices)
    listed = said.partition("choose from")[2]          # newer Pythons write the names without quotes
    return code == 2, said, faults(said) + [f"not printed whole: {n!r}" for n in names
                                            if not re.search(rf"(?<![\w-]){re.escape(n)}(?![\w-])", listed)]


def add_hands_its_chat_line_and_its_step_whole_under_the_longest_key(home, monkeypatch):
    """add's "Ask it in chat as" line (P339) and the update step it hands (P157), with a 64-character lane key."""
    said = an_ask()
    step = [ln for ln in said.split("\n") if ln.startswith("  pitboard update A1 --lane " + KEY)]
    return True, said, faults(said, KEY, f"  pitboard update A1 --lane {KEY} ",
                              words=(f"A1 recorded in lane {KEY}", 'Ask it in chat as: "A1: Merge it now?"')) + ([] if step and step[0].rstrip().endswith('"')
                                                                         else [f"the step is not one whole line: {step}"])


def update_hands_its_step_whole_under_the_longest_key(home, monkeypatch):
    an_ask()
    code, said = run("update", "A1", "--lane", KEY, "--title", "Merge it now, or after the run?")
    return code == 0, said, faults(said, f"  pitboard update A1 --lane {KEY} ")


def doubled(title):
    """Two asks under A1, as an older copy of Pit Board could leave them (P76's own way of writing them)."""
    store.ensure_home()
    now = datetime.now(timezone.utc) - timedelta(seconds=60)
    lines = []
    for n in (1, 2):
        ev = contract.make_event("asked", uid=contract.new_id(), ask="A1", lane=KEY, lane_name=KEY, machine="studio-1",
                                 session_id=None, by="agent", ts=contract.ts_of(now + timedelta(milliseconds=n)),
                                 data={"kind": "question", "severity": "blocking", "source": "agent",
                                       "title": f"{title} {n}", "suggested": "yes"})
        lines.append(json.dumps(contract.prepare(ev), ensure_ascii=False, separators=(",", ":")) + "\n")
    with open(store.log_path(KEY), "ab") as f:
        f.write("".join(lines).encode("utf-8"))


def a_stop_names_an_asks_whole_title(home, monkeypatch):
    """A stop that lists asks (`_who`, when one ID names two asks: "give the same command again with the uid of the one
    you mean") shows each title whole: it is the person's way to choose (P339)."""
    doubled(TITLE)
    code, said = run("done", "A1", "--lane", KEY)
    return code == 4, said, faults(said, words=(f"{TITLE} 1", f"{TITLE} 2"))


def the_lanes_folder_that_cannot_be_read_is_named_whole(home, monkeypatch):
    """store.Unread for the lanes folder (P339): `list --all-lanes` names the folder, whole."""
    if ON_WINDOWS or IS_ROOT:
        pytest.skip(NO_MODE_HERE)
    an_ask()
    lanes = os.path.dirname(store.log_path(KEY))
    os.chmod(lanes, 0)
    try:
        code, said = run("list", "--all-lanes")
    finally:
        os.chmod(lanes, 0o700)
    return code != 0, said, faults(said, short(lanes))


def an_unexpected_error_with_a_path_says_the_path_whole(home, monkeypatch):
    """The last stop: "unexpected error" carries the file it was about (P339)."""
    where = str(home / ("a-file-with-a-long-name-" + "n" * 70))
    shown = repr(where)[1:-1]                       # as Python's own error writes a path: on Windows \\ for each \

    def broken(args):
        raise OSError(errno.EACCES, "Permission denied", where)
    an_ask()
    monkeypatch.setitem(cli.COMMANDS, "board", broken)
    code, said = run("board", "--lane", KEY)
    return code == 1, said, faults(said, shown)


def setups_plan_names_every_path_whole(home, monkeypatch):
    """P153: setup's plan, under a home longer than the width: each path in it is whole."""
    code, said = run("setup", "--minimal")
    return code == 0, said, faults(said, str(home))


def a_folders_plan_names_its_record_and_hands_its_command_whole(home, monkeypatch, tmp_path):
    """P153 (the line that names the record file) and P157 (the install command), in setup's plan for one folder."""
    if os.name == "nt":
        pytest.skip("on Windows setup --folder refuses: this version does not count the sessions there")
    folder = tmp_path / ("a-project-folder-with-a-long-name-" + "p" * 70)
    folder.mkdir()
    code, said = run("setup", "--folder", str(folder))
    return True, said, faults(said, str(folder), "plugin install --scope local")


def versions_step_for_a_home_open_to_others_is_whole(home, monkeypatch):
    """P157: version's "to close them: <the home's own pitboard> setup --minimal --apply" for a home that its group can
    write, whole on its line."""
    from pitboard import leave
    if ON_WINDOWS or IS_ROOT:
        pytest.skip(NO_MODE_HERE)
    an_ask()
    os.chmod(home, 0o775)
    try:
        code, said = run("version")
    finally:
        os.chmod(home, 0o700)
    want = "  to close them: " + leave._shell(os.path.join(str(home), "bin", "pitboard")) + cli.STEP
    step = [ln for ln in said.split("\n") if "to close them: " in ln]
    return True, said, (faults(said, want) + ([] if step else ["no step was handed"]))


def the_board_may_still_cut_a_view_line(home, monkeypatch):
    """A view keeps G6.8: an ask's row in the board may end with the mark; the board cuts with its own cutter
    (render.cut), not the CLI's, and a view's cut is for 0.1.8. Here so that a cure that stops every cut is seen,
    and asked about, not taken in silence."""
    an_ask(title=TITLE)
    code, said = run("board", "--lane", KEY, "--plain")
    return code == 0, said, ([] if cut_lines(said) else ["no view line was cut: a view's cut is 0.1.8's, not this"])


CASES = {f.__name__.replace("_", " "): f for f in (
    any_stop_from_the_one_place_a_stop_is_printed, a_command_that_is_not_one_names_every_command,
    add_hands_its_chat_line_and_its_step_whole_under_the_longest_key, update_hands_its_step_whole_under_the_longest_key,
    a_stop_names_an_asks_whole_title, the_lanes_folder_that_cannot_be_read_is_named_whole,
    an_unexpected_error_with_a_path_says_the_path_whole, setups_plan_names_every_path_whole,
    a_folders_plan_names_its_record_and_hands_its_command_whole, versions_step_for_a_home_open_to_others_is_whole,
    the_board_may_still_cut_a_view_line)}


@pytest.mark.parametrize("name", sorted(CASES))
def test_G6_8_P339_a_line_to_act_on_is_printed_whole(home, monkeypatch, tmp_path, name):
    """P339's row, with P153's and P157's: each stop, need-you or step line under the longest home and key."""
    case = CASES[name]
    args = (home, monkeypatch, tmp_path) if "tmp_path" in case.__code__.co_varnames[:3] else (home, monkeypatch)
    ended_right, said, found = case(*args)
    assert ended_right and not found, f"{name}:\n" + "\n".join(found) + "\n--- what was printed:\n" + said


# ---------------------------------------------------------------- P153 and P157, each under its own row's name

def a_folders_plan_hands_its_install_command_whole(home, monkeypatch, tmp_path):
    """P157 as first seen: the line of the folder's plan that installs the plugin names the `claude` it runs, here one
    in a folder whose path alone is longer than the width (this run's own stand-in, put first on PATH)."""
    import shutil
    folder = tmp_path / "project"
    folder.mkdir()
    bin_dir = tmp_path / ("a-folder-that-holds-claude-" + "c" * 80)
    bin_dir.mkdir()
    stand_in = shutil.which("claude")
    shutil.copy2(stand_in, bin_dir / os.path.basename(stand_in))
    monkeypatch.setenv("PATH", str(bin_dir) + os.pathsep + os.environ["PATH"])
    code, said = run("setup", "--folder", str(folder))
    step = [ln for ln in said.split("\n") if ln.rstrip().endswith("plugin install --scope local")]
    return True, said, [] if step and str(bin_dir) in step[0] else [f"the install line is not one whole line: {step}"]


def the_step_add_and_update_hand_is_one_whole_line(home, monkeypatch):
    """P157: the update step that add and update hand, under the longest key: one line, whole."""
    step = f'  pitboard update A1 --lane {KEY} --stops "{cli.STOPS_PLACE}"'
    said = an_ask()
    code, again = run("update", "A1", "--lane", KEY, "--title", "Merge it now, or after the run?")
    return code == 0, said + again, [f"not one whole line in {n}: {step!r}" for n, t in (("add", said), ("update", again))
                                      if step not in t.split("\n")]


def the_step_at_the_width_itself(home, monkeypatch):
    """P157, at the edge itself: the same step at exactly the width (100 columns) and one past it (101)."""
    found, said = [], ""
    for n in (56, 57):
        key = "e" * n
        step = f'  pitboard update A1 --lane {key} --stops "{cli.STOPS_PLACE}"'
        assert len(step) == cli.WIDTH + n - 56, len(step)
        out = an_ask(key)
        said += out
        if step not in out.split("\n"):
            found.append(f"{len(step)} columns: not one whole line: {step!r}")
    return True, said, found


def versions_close_step_is_one_whole_line(home, monkeypatch):
    """P157: version's step for a home its group can write, in a home where the launcher's copy finds no installed
    version: one line, whole."""
    from pitboard import leave
    if ON_WINDOWS or IS_ROOT:
        pytest.skip(NO_MODE_HERE)
    an_ask()
    os.chmod(home, 0o775)
    try:
        code, said = run("version")
    finally:
        os.chmod(home, 0o700)
    step = "  to close them: " + leave._shell(os.path.join(str(home), "bin", "pitboard")) + cli.STEP
    return True, said, ([] if "installed not known" in said else ["an installed version was found"]) + (
        [] if step in said.split("\n") else [f"not one whole line: {step!r}"])


def the_launchers_own_stop_hands_its_commands_whole(home, monkeypatch, tmp_path):
    """P157: where the launcher's copy finds no installed version (Claude Code's plugin list has no Pit Board, and Pit
    Board's files are still in its home), the launcher's own stop hands commands, written by launch.py and leave.py
    themselves, not through the CLI's printer. Under a home folder longer than the width, run as a person runs it:
    with no copy in Pit Board's home, uninstall's line to delete the folder (launch.left_words); with the copy there,
    the step to run it (leave.nowhere), handed by any command but uninstall (uninstall runs the copy itself). Each
    form of the delete line on Windows is read from the same builder."""
    if ON_WINDOWS:
        pytest.skip("Windows: each shell's form is typed on the test laptop (W1); bash here")
    import shutil
    import subprocess
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    found, said = [], ""
    for copy in (False, True):
        user = tmp_path / ("copy-" if copy else "bare-") / ("a-home-folder-with-a-long-name-" + "u" * 80)
        v = user / ".claude" / "plugins" / "cache" / "thewindstorm" / "windstorm-pit-board" / "0.1.6"
        for part in ("pitboard", "bin", "hooks", ".claude-plugin"):
            shutil.copytree(os.path.join(root, part), str(v / part), ignore=shutil.ignore_patterns("__pycache__"))
        (v / ".orphaned_at").write_text("1765245000000")
        (user / ".claude" / "plugins" / "installed_plugins.json").write_text(json.dumps({"version": 2, "plugins": {}}))
        pb = user / ".pitboard"
        pb.mkdir()
        (pb / "config.json").write_text("{}\n")
        if copy:
            for part in ("pitboard", "bin"):
                shutil.copytree(os.path.join(root, part), str(pb / part), ignore=shutil.ignore_patterns("__pycache__"))
        env = with_python({"HOME": str(user), "USERPROFILE": str(user), "PATH": NO_CLAUDE_PATH})
        cmd = "list" if copy else "uninstall --apply"
        r = subprocess.run([claude_code_shell("bash"), "-c", f"'{v}/bin/pitboard' {cmd}"], env=env,
                           capture_output=True, text=True, encoding="utf-8", timeout=120)
        out = r.stdout + r.stderr
        said += out
        want = ("· run ~/.pitboard/bin/pitboard uninstall" if copy else f"    rm -r -- '{pb}'")  # ~: the copy's own
        if r.returncode != 1 or "no installed version found" not in out:                          # way of naming it
            found.append(f"not the launcher's stop ({'copy' if copy else 'no copy'}): exit {r.returncode}")
        elif not any(ln.rstrip().endswith(want) for ln in out.split("\n")) or str(pb) not in out:
            found.append(f"not handed whole ({'copy' if copy else 'no copy'}): {want!r}, in {pb}")
    long_home = "C:\\Users\\" + "w" * 90 + "\\.pitboard"
    real = launch.os.name
    launch.os.name = "nt"                                       # for this one call only: the builder's Windows forms
    try:
        forms = launch._delete_lines(long_home)
    finally:
        launch.os.name = real
    for form in ("Remove-Item -LiteralPath '" + long_home + "' -Recurse -Force", 'rmdir /s /q "' + long_home + '"',
                 "rm -r -- '" + long_home.replace("\\", "/") + "'"):
        if ("    " + form) not in forms.split("\n"):
            found.append(f"a Windows form not whole on its line: {form!r}")
    return True, said + forms, found


P153_CASES = {f.__name__.replace("_", " "): f for f in (setups_plan_names_every_path_whole,
                                                         a_folders_plan_names_its_record_and_hands_its_command_whole)}
P157_CASES = {f.__name__.replace("_", " "): f for f in (the_step_add_and_update_hand_is_one_whole_line,
                                                         the_step_at_the_width_itself,
                                                         versions_close_step_is_one_whole_line,
                                                         a_folders_plan_hands_its_install_command_whole,
                                                         the_launchers_own_stop_hands_its_commands_whole)}


def _run_case(case, home, monkeypatch, tmp_path, name):
    if os.name == "nt" and case.__name__.startswith("a_folders_plan"):
        pytest.skip("on Windows setup --folder refuses: this version does not count the sessions there")
    args = (home, monkeypatch, tmp_path) if "tmp_path" in case.__code__.co_varnames[:3] else (home, monkeypatch)
    ended_right, said, found = case(*args)
    assert ended_right and not found, f"{name}:\n" + "\n".join(found) + "\n--- what was printed:\n" + said


@pytest.mark.parametrize("name", sorted(P153_CASES))
def test_G18_1_P153_a_plan_never_cuts_a_path(home, monkeypatch, tmp_path, name):
    """P153's row: setup's plan, and the plan for one folder, under a home and a folder longer than the width: every
    character of each path is in the plan."""
    _run_case(P153_CASES[name], home, monkeypatch, tmp_path, name)


@pytest.mark.parametrize("name", sorted(P157_CASES))
def test_G18_1_P157_a_line_that_shows_a_command_is_never_cut(home, monkeypatch, tmp_path, name):
    """P157's row: each line that shows a command to type, under the longest key and a home longer than the width,
    at the width itself and one past it, and in a home where the launcher's copy finds no installed version (version
    says "installed not known"). The other lines that show a command were read once, with the build."""
    _run_case(P157_CASES[name], home, monkeypatch, tmp_path, name)

def test_G6_8_P339_the_words_check_takes_a_wrap_at_a_space_and_nothing_less():
    """The check of prose itself: a sentence broken at a space, the next line indented, is said whole; the same
    sentence with one word dropped, a doubled space, or a word broken inside is not."""
    said = "pitboard: Give your user read on it, then\n  run the same command again."
    want = "then run the same command again."
    assert faults(said, words=(want,)) == []
    for bad in ("pitboard: Give your user read on it, then\n  run the command again.",
                "pitboard: Give your user read on it, then\n  run the  same command again.",
                "pitboard: Give your user read on it, then\n  run the sa\nme command again."):
        assert faults(bad, words=(want,)) == [f"not said whole by words: {want!r}"], bad
