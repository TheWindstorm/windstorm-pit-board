"""P417 (G10.7): a typed answer is recorded and the agent told, or the screen says in one line what became of it, also
where a file of Pit Board's code is there but damaged, or closed to this account. P396 held that for a missing file.

Seen 2026-12-23 on Linux by whole commands, each file of the installed version closed (mode 000), cut in half, emptied
or overwritten with null bytes in turn. With 0.1.7 a typed `ok A1` was lost for 9 to 12 of its 22 files, by the damage.
For most of them the hook ended 0 and the screen showed nothing; for launch.py and cli.py Python's own error text stood
there, by the damage. With hooks.py damaged the status line went on saying `1 ask` and `version` said that all was well.
An empty launch.py can still be run, and does nothing. Seen in real Claude Code sessions (2.1.356) too, with hooks.py, store.py and contract.py.

Held by class, in three places: the hook line asks for proof that launch.py came to its end; the outermost place of a
hook says it when a typed answer met any error at all, and how far the answer came; and each file ends with a line that
names it (launch.py has had one since P129), for a file that is cut at a line's end and still compiles. table_p417.py
runs the whole table; here is a part of it.
"""
import json
import os
import re
import shutil
import subprocess
import sys

import pytest

import table_p417 as table
from pitboard import compiled, hooks, leave
from scratch import scratch_env
from table_p417 import CUTS, FILES, START, bad, damage, typed
from test_g10_7_p396_a_missing_file_of_the_code_is_named_with_its_step import STEP, WORKS_WITHOUT, own
from test_g21_4_p363_new_code_runs_under_every_earlier_launcher import RELEASES
from test_g6_2_p64_version_says_what_is_there import ROOT, by_copy, world  # noqa: F401  (the fixture)
from test_g7_0_p238_each_hook_line_runs_in_sh_and_in_windows_powershell import EVENTS, SHELLS
from test_g7_0_p416_no_start_of_a_hook_ends_with_the_blocking_code import needs_modes

DAMAGES = [pytest.param("closed", marks=needs_modes), *CUTS]
TWO = [DAMAGES[0], "between two functions"]                 # closed, and cut where it still compiles
in_each_way = pytest.mark.parametrize("how", DAMAGES)
in_each_shell = pytest.mark.parametrize("shell", SHELLS)
NEXT = r"\. Next step: (let your account read it, or )?uninstall the plugin and install it again\. The folder: "
ON_THE_ROAD = ["__init__.py", "cli.py", "compiled.py", "flags.py", "hooks.py", "launch.py", "leave.py", "store.py"]


def fault(n, how, its="its", it="it"):
    return f"{it} cannot read pitboard/{n}" if how == "closed" else f"{its} pitboard/{n} is damaged"


def not_said(r, ver, n, how):
    """What is wrong with a hook that was to name the file to the person and say nothing to the agent ([]: nothing)."""
    why = (r"its pitboard/leave\.py could not be loaded \(\w+\)" if n == "leave.py" else re.escape(fault(n, how)))
    m = re.match("Pit Board recorded nothing: " + why + NEXT, r.stderr)
    good = (m and (r.returncode, r.stdout, r.stderr[m.end():]) == (1, "", f"{ver}\n")
            and m.end() - len(" The folder: ") <= 150 and (n == "leave.py" or bool(m[1]) == (how == "closed")))
    return [] if good else [f"{n}: exit {r.returncode}, {r.stdout[-200:]!r}, {r.stderr[-400:]!r}"]


def plant(path, at, line):
    text = path.read_text(encoding="utf-8")
    assert at in text, at
    path.write_text(text.replace(at, at + line + "\n", 1), encoding="utf-8")


@in_each_shell
@in_each_way
def test_G10_7_P417_a_typed_answer_is_told_or_the_screen_says_so_for_each_file(world, how, shell):
    home, pb, ver, reg = world
    homes = table.Homes(home, pb, ver, shell)
    on_windows = os.name == "nt"                            # three times as slow there: the files an answer needs
    part = on_windows or how in ("half", "null bytes")
    files = [n for n in FILES if n not in WORKS_WITHOUT] + ([] if part else sorted(WORKS_WITHOUT))
    found = {}
    for warm in (False, True):                              # with nothing kept compiled, and with it, turn about
        found.update(table.cells(homes, [how], files[warm::2], (warm,)))
    assert not bad(found), "\n".join(f"{k}: {v}" for k, v in bad(found).items())
    told = {k[0] for k, v in found.items() if v == "told"}
    assert told - {"__init__.py"} == (set() if part else WORKS_WITHOUT), told


@in_each_shell
def test_G10_7_P417_a_fault_in_whole_code_never_loses_an_answer_in_silence_either(world, shell):
    """A part of the functions that run for a typed answer, each made to raise at its first call."""
    home, pb, ver, reg = world
    found = table.faults(table.Homes(home, pb, ver, shell), every=30 if os.name == "nt" else 15)
    assert not bad(found), "\n".join(f"{k}: {v}" for k, v in bad(found).items())
    assert "said" in found.values() and "told" in found.values(), found


@pytest.mark.parametrize("how", TWO)
@pytest.mark.parametrize("name", ["page.py", "store.py"])
def test_G10_7_P417_the_start_names_the_file_and_after_the_step_the_answer_is_taken(world, how, name):
    home, pb, ver, reg = world
    assert own(home, ver, "hook", "session-start", input=START).returncode == 0
    assert own(home, ver, "add", "--lane", "session-s1", "--title", "one", "--suggested", "yes").returncode == 0
    give_back = damage(ver / "pitboard" / name, how)
    start = own(home, ver, "hook", "session-start", input=START)
    if name in WORKS_WITHOUT:
        said = json.loads(start.stdout)["systemMessage"]
        assert (start.returncode, start.stderr) == (0, "") and "A1 " in start.stdout, start
        assert re.search("(?m)^" + re.escape(fault(name, how, "Pit Board's", "Pit Board")) + NEXT + re.escape(str(ver))
                         + "$", said), said
    else:
        assert not_said(start, ver, name, how) == []
        assert not_said(own(home, ver, "hook", "user-prompt-submit", input=typed("ok A1")), ver, name, how) == []
    give_back()
    start = own(home, ver, "hook", "session-start", input=START)
    assert start.returncode == 0 and "systemMessage" not in start.stdout and not start.stderr, start    # as before
    whole = own(home, ver, "hook", "user-prompt-submit", input=typed("ok A1"))
    assert "approved A1" in whole.stdout and not whole.stderr, whole


@pytest.mark.parametrize("how", TWO)
def test_G10_7_P417_version_never_says_installed_of_a_damaged_file_and_no_command_ends_in_a_traceback(world, how):
    home, pb, ver, reg = world
    faults = []
    for n in ON_THE_ROAD if how == "closed" else FILES:
        give_back = damage(ver / "pitboard" / n, how)
        r = by_copy(home, "version")
        said = r.stdout + r.stderr
        if r.returncode != 1 or "installed" in r.stdout or "Traceback" in said:
            faults.append(f"{n}: version: exit {r.returncode}: {said[:300]}")
        if "could not read Pit Board" not in said and (n not in said or STEP not in said):       # P19's words
            faults.append(f"{n}: version names no file or no step: {said[:300]}")
        for argv in ((("list", "--lane", "t"), ("status",)) if how == "closed" else ()):
            said = by_copy(home, *argv)
            if "Traceback" in said.stdout + said.stderr:
                faults.append(f"{n}: {argv}: {said.stderr[-300:]}")
        give_back()
    assert not faults, "\n".join(faults)
    assert by_copy(home, "version").returncode == 0


def test_G10_7_P417_version_names_a_file_with_its_last_line_that_does_not_compile(world):
    home, pb, ver, reg = world
    plant(ver / "pitboard" / "page.py", "import os\n", "def broken(:")
    r = by_copy(home, "version")
    assert r.returncode == 1 and "pitboard/page.py is damaged" in r.stderr and "installed" not in r.stdout, r


@in_each_shell
@pytest.mark.parametrize("how", ["half", "empty", "null bytes", "a line's end", "it raises"])
def test_G10_7_P417_each_hooks_line_asks_for_proof_that_launch_py_came_to_its_end(world, shell, how):
    home, pb, ver, reg = world
    path = ver / "pitboard" / "launch.py"
    was = path.read_text(encoding="utf-8")
    if how in CUTS:
        damage(path, how)
    else:
        path.write_text(was[:was.index('\nif __name__ == "__main__":')] if how == "a line's end" else
                        was.replace("import json\n", "import json\nraise KeyError('planted')\n", 1), encoding="utf-8")
    for event in EVENTS:
        r = table.hook(shell, home, ver, event, typed("ok A1"))
        said = r.stderr.decode("utf-8")
        assert (r.returncode, r.stdout) == (1, b"") and len(said.splitlines()) == 1, (event, r)
        assert re.match(r"Pit Board (cannot read its own file \((Syntax|Value)Error\)|did not run its own file to the "
                        r"end \((nothing in it ran|KeyError)\))\. Next step: ", said), said
    path.write_text(was, encoding="utf-8")
    r = table.hook(shell, home, ver, "user-prompt-submit", typed("hello"))
    assert (r.returncode, r.stderr) == (0, b"") and b"Pit Board: you are lane" in r.stdout, r
    r = table.hook(shell, home, ver, "stop", typed(""))                 # a hook with nothing to say leaves proof too
    assert (r.returncode, r.stdout, r.stderr) == (0, b"", b""), r


@pytest.mark.parametrize("name", ["hooks.py", "leave.py"])
@pytest.mark.parametrize("how", TWO)
def test_G10_7_P417_the_log_names_the_file_and_the_other_hooks_let_the_session_go_on_in_silence(world, name, how):
    home, pb, ver, reg = world
    damage(ver / "pitboard" / name, how)
    for event in EVENTS:
        r = own(home, ver, "hook", event, input=START if event == "session-start" else typed("hello"))
        lines = (pb / "logs" / "pitboard.log").read_text(encoding="utf-8").splitlines()
        assert name in lines[-1] and f" {event} - " in lines[-1], (event, lines)
        if event in ("session-start", "user-prompt-submit"):
            assert not_said(r, ver, name, how) == [], event
        else:
            assert (r.returncode, r.stdout, r.stderr) == (0, "", ""), (event, r)


@pytest.mark.parametrize("name,at,error", [
    ("hooks.py", "def handle(name, raw):\n", "OSError(13, 'no', '/x/y.py')"), ("store.py", "import json\n", "KeyError(1)"),
    ("hooks.py", "import json\n", "AttributeError('planted')"), ("cli.py", "import json\n", "OSError(13, 'no', '/x/y.py')")])
def test_G10_7_P417_an_error_inside_whole_code_is_said_for_an_answer_and_for_nothing_else(world, name, at, error):
    home, pb, ver, reg = world
    plant(ver / "pitboard" / name, at, ("    " if at.startswith("def") else "") + f"raise {error}")
    kind = "PermissionError" if "OSError" in error else error.split("(")[0]
    for event, given in (("session-start", START), ("user-prompt-submit", typed("hello"))):
        r = own(home, ver, "hook", event, input=given)
        assert (r.returncode, r.stdout, r.stderr) == (0, "", ""), (event, r)
    log = (pb / "logs" / "pitboard.log").read_text(encoding="utf-8")
    assert kind in log and "damaged" not in log, log
    for answer in ("ok A1", "no A1", "pb ok A1"):
        r = own(home, ver, "hook", "user-prompt-submit", input=typed(answer))
        assert (r.returncode, r.stdout, r.stderr) == (1, "", leave.FAULT["nothing"].format(kind) + "\n"), (answer, r)


@pytest.mark.parametrize("answer", ["ok A1", "no A1", "pb ok A1", "pb no A1"])
def test_G10_7_P417_an_answer_that_was_recorded_and_not_told_is_said_so(world, answer):
    home, pb, ver, reg = world
    table.Homes(home, pb, ver, "sh")
    plant(ver / "pitboard" / "cli.py", "def _label(a, state):\n", "    1 / 0")
    r = own(home, ver, "hook", "user-prompt-submit", input=typed(answer))
    kept = (pb / "lanes" / "session-s1.jsonl").read_text(encoding="utf-8")
    assert '"answered"' in kept or '"declined"' in kept, kept
    assert (r.returncode, r.stdout, r.stderr) == (1, "", leave.FAULT["recorded"].format("ZeroDivisionError") + "\n"), r


def test_G10_7_P417_what_counts_as_an_answer_is_what_the_prompt_hook_reads_as_one():
    texts = [f"{a}{v}{b}{ids}{c}" for a in ("", " \n") for b in (" ", "\t", "")
             for v in ("ok", "OK", "yes", "approve", "approved", "no", "decline", "Declined", "pb ok", "pb no", "pb", "okay",
                       "pb ok A1 no", "pb,ok", "pb hello", "do", "pb ok all, no")
             for ids in ("A1", "a1", "A1 A2", "A1, A2,A3", "all", "A0", "A01", "A", "A1 and A2", "1", "")
             for c in ("", ".", "!", " .", "?", " \n", ",")]
    wrong = [t for t in texts if leave.is_answer(typed(t)) != hooks.reads_as_an_answer(t)]
    assert {t for t in wrong if hooks.reads_as_an_answer(t)} <= {t for t in texts if t.split() == ["pb", ","]}  # no ID
    more = [re.findall(r"A\d", t.upper()) for t in wrong if not hooks.reads_as_an_answer(t)]
    assert all(len(set(ids)) < len(ids) for ids in more), wrong     # one ID twice: refused, and an answer all the same
    assert sum(leave.is_answer(typed(t)) for t in texts) > 200
    for raw in (None, "", "{", "[]", "3", '{"prompt": 3}', "[" * 100000):
        assert leave.is_answer(raw) is False


@pytest.mark.parametrize("made", [lambda d: d.replace(b"\n", b"\r\n"), lambda d: d.rstrip(b"\n"),
                                  lambda d: d + b"\n \n\n", lambda d: d.replace(b"\n", b"\r\n") + b"\r\n\r\n"],
                         ids=["CR LF", "no newline at the end", "blank lines after it", "CR LF and blank lines"])
def test_G10_7_P417_another_line_end_or_blank_lines_after_it_are_no_damage(world, made):
    home, pb, ver, reg = world
    homes = table.Homes(home, pb, ver, "sh")
    homes.back()
    for n in FILES:
        path = ver / "pitboard" / n
        path.write_bytes(made(path.read_bytes().replace(b"\r\n", b"\n")))
    r = by_copy(home, "version")
    assert r.returncode == 0 and "installed" in r.stdout, r
    assert table.judge(table.hook("sh", home, ver, "user-prompt-submit", typed("ok A1")), pb) == "told"


def test_G10_7_P417_an_earlier_launcher_runs_these_files_and_the_answer_is_said_all_the_same(world):
    """The home's copy and an open session's own folder stay an earlier version's until they are written anew (P363)."""
    home, pb, ver, reg = world
    homes = table.Homes(home, pb, ver, "sh")
    old = ver.parent / "0.1.6" / "pitboard"
    old.mkdir(parents=True)
    shutil.copyfile(os.path.join(RELEASES, "0.1.6", "launch.py"), old / "launch.py")

    def run(name="", how=""):
        homes.back()
        give_back = damage(ver / "pitboard" / name, how) if name else None
        r = subprocess.run([sys.executable, "-I", str(old / "launch.py"), "hook", "user-prompt-submit"],
                           env=scratch_env({"HOME": str(home), "PATH": os.environ["PATH"]}), capture_output=True,
                           input=typed("ok A1").encode(), timeout=60)
        if give_back:
            give_back()
        return table.judge(r, pb)
    assert run() == "told"
    for name in ("hooks.py", "leave.py"):                  # not one that is loaded at the start: the row's limit
        for how in ("half", "empty"):
            assert run(name, how) == "said", (name, how)


def test_G10_7_P417_an_earlier_versions_files_are_not_judged_by_a_line_they_never_had(tmp_path):
    folder = tmp_path / "0.1.7" / "pitboard"
    folder.mkdir(parents=True)
    for n in FILES:
        with open(os.path.join(ROOT, "pitboard", n), "rb") as f:
            (folder / n).write_bytes(b"\n".join(ln for ln in f.read().splitlines() if b"# P417: the last" not in ln))
    root = str(folder.parent)
    assert leave.lost_code(root, KeyError("x")) == leave.lost_code(root, ImportError("x")) == []
    with open(os.path.join(ROOT, "pitboard", "cli.py"), "rb") as f:                      # the control: one that has it
        (folder / "cli.py").write_bytes(f.read())
    assert leave.lost_code(root, KeyError("x")) == ["pitboard/__init__.py", "pitboard/compiled.py"]


def test_G10_7_P417_every_file_of_the_code_ends_with_its_own_last_line():
    for n in FILES:
        with open(os.path.join(ROOT, "pitboard", n), "rb") as f:
            source = f.read()
        lines = source.splitlines()
        assert compiled.whole(source, n) and compiled.whole(lines[-1], n), f"{n} does not end with its last line"
        assert not compiled.whole(b"\n".join(lines[:-1]), n), f"{n}: a cut file could hold it"
