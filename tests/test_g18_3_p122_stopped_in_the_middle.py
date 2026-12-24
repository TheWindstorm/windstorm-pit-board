"""P122 (G18.3): whatever stops an uninstall in the middle, its last lines still say what went, what stayed and the
one next step, and the command a person needs for that step is still there: the launcher goes last, or the step
names what takes its place. It does not go on past the error and guesses nothing; the exit is not 0.

Seen 2026-11-25 in made homes, with the code of the 0.1.3 release head, through the home's own launcher: a folder
that cannot be listed inside one of Pit Board's folders ended the plan and `--apply` in a Python traceback with none
of the last lines; by then `--apply` had put the status line setting back, taken part of the home away, and the
launcher with it, so the same line typed once more answered "no such file". With one of Pit Board's own folders
made unlistable, `--apply` ended with its last lines and exit 11, and the launcher was gone all the same.

Each test here stops the uninstall at one place, reads the last lines, puts right what they name, and takes the
printed step as printed: the line is handed to a shell with the made home as HOME.
"""
import io
import json
import os
import subprocess

import pytest

from claude_list import listed_for_the_account, taken_off_by_claude_code
from conftest import IS_ROOT, NO_CLAUDE_PATH, native, claude_code_shell, shut, typed_in_the_shell, with_python
from pitboard import cli, leave as L
import winform as W
from told import step_line

MINE_TEXT = json.dumps({"statusLine": {"type": "command", "command": "echo mine"}}, indent=4) + "\n"


def world(root, monkeypatch):
    """A made HOME with Pit Board set up by `setup --minimal --apply`, one lane log, and something of Pit Board's
    own in each of its folders."""
    home = root / "home"
    (home / ".claude").mkdir(parents=True)
    (home / ".claude" / "settings.json").write_text(MINE_TEXT)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.delenv("PITBOARD_HOME", raising=False)
    monkeypatch.setenv("PATH", NO_CLAUDE_PATH)
    out, err = io.StringIO(), io.StringIO()
    listed_for_the_account(home / ".claude")          # P63 (c): Pit Board installed, as on the README's road
    assert cli.main(["setup", "--minimal", "--apply"], stdout=out, stderr=err) == 0, err.getvalue()
    taken_off_by_claude_code(home / ".claude")        # P63 (c): then Claude Code's own uninstall took the plugin off
    pb = home / ".pitboard"
    (pb / "lanes").mkdir(exist_ok=True)
    (pb / "lanes" / "api.jsonl").write_text(json.dumps({"type": "asked", "uid": "u1"}) + "\n")
    for sub, name in (("state", "api.json"), ("update", "pin"), ("update/generation-shown", "0.1.3")):
        (pb / sub).mkdir(mode=0o700, parents=True, exist_ok=True)
        (pb / sub / name).write_text("1\n")
    return home, pb


def run(*argv):
    out, err = io.StringIO(), io.StringIO()

    def no_claude(args, **kw):
        return subprocess.CompletedProcess(args, 0, "", "")
    code = L.main(list(argv), stdin=io.StringIO(""), stdout=out, stderr=err, run=no_claude)
    return code, out.getvalue() + err.getvalue()


def entry(p):
    if os.path.islink(p):
        return "link"
    return "folder" if os.path.isdir(p) else "file" if os.path.exists(p) else "nothing"


def tree(root):
    return sorted((os.path.relpath(os.path.join(d, n), root), entry(os.path.join(d, n)))
                  for d, dirs, files in os.walk(root) for n in dirs + files)


def step_of(text):
    """The one next step: the numbered block printed last (P20), whose last item ends "then run:", and the line to
    type on a line of its own under it."""
    return step_line(text)


def own_step(pb, *words):
    """The step that runs the home's own copy: ~/.pitboard/bin/pitboard on Linux and macOS; on Windows Python by its
    full path on the home's launch.py, said in each shell's form (P184, P216; tests/winform.py)."""
    if os.name == "nt":
        return W.said([W.own_argv(pb, "uninstall", *words)])
    return " ".join(["~/.pitboard/bin/pitboard", "uninstall", *words])


def names_own(line, pb, *words):
    """The step names the home's own copy with these words: on Linux and macOS it ends with them, as before; on Windows
    it is that step, whole."""
    if os.name == "nt":
        return line == own_step(pb, *words)
    return line.endswith(" ".join(["bin/pitboard", "uninstall", *words]))


def take(line, home):
    """The printed line, as printed, by a shell whose HOME is the made home; no `claude` on its PATH. On Windows the
    step says a line for each shell: the one named for Git Bash, in Git Bash."""
    r = subprocess.run([claude_code_shell("bash"), "-c", typed_in_the_shell(line)], env=with_python({"HOME": str(home), "PATH": NO_CLAUDE_PATH, "LANG": "C.UTF-8"}),
                       stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=120, cwd=str(home))
    return r.returncode, r.stdout + r.stderr


def whole(home, pb):
    """What a finished uninstall leaves of this world: the person's lane log, and their own status line setting."""
    left = sorted(os.listdir(pb)) if os.path.isdir(pb) else []
    mine = json.loads((home / ".claude" / "settings.json").read_text()).get("statusLine") == json.loads(MINE_TEXT)["statusLine"]
    return left == ["lanes"] and mine, left


LISTINGS = (".", "bin", "pitboard", "state", "update", "update/generation-shown", "lanes", "logs")


@pytest.mark.parametrize("mode", (0, 0o300), ids=("shut", "entered but not listed"))
@pytest.mark.parametrize("folder", LISTINGS)
def test_G18_3_P122_a_folder_of_pit_boards_that_cannot_be_listed_ends_with_last_lines_and_a_step_that_finishes(
        tmp_path, monkeypatch, folder, mode):
    if IS_ROOT:
        pytest.skip("root lists every folder")
    home, pb = world(tmp_path, monkeypatch)
    p = str(pb) if folder == "." else str(pb / folder)
    os.makedirs(p, mode=0o700, exist_ok=True)
    was = tree(home)
    opened = shut(p, mode)                                              # opened again after the test, whatever it does
    faults = []
    try:
        plan_code, plan = run()
    except Exception as e:  # noqa: BLE001 - the fault this row is about
        raise AssertionError(f"{folder}: the plan ended in {type(e).__name__}: {e}, with none of its last lines")
    before = tree(home)
    try:
        code, done = run("--apply")
    except Exception as e:  # noqa: BLE001
        raise AssertionError(f"{folder}: --apply ended in {type(e).__name__}: {e}, with none of its last lines; "
                             f"the home's launcher after it: {entry(pb / 'bin' / 'pitboard')}")
    if code == 0:
        faults.append(f"{folder}: --apply ended 0 with a folder of Pit Board's that cannot be listed: {done}")
    if "an error it does not know" in done and (tree(home) != before or "Nothing changed." not in done):
        faults.append(f"{folder}: stopped by an error it does not know, and something was changed all the same, or the "
                      f"last lines do not say that nothing was: {done}")
    line = step_of(done)
    if not line:
        faults.append(f"{folder}: the last two lines are not the one next step with its line to type: {done[-400:]!r}")
    if "Traceback" in done or "Traceback" in plan:
        faults.append(f"{folder}: a traceback was printed")
    opened()                                                            # put right what the lines name
    if tree(home) != was:                                               # never taken for empty: nothing went
        faults.append(f"{folder}: it went on past the listing that failed: {sorted(set(was) ^ set(tree(home)))}")
    if line:
        rc, said = take(line, home)
        ok, left = whole(home, pb)
        if rc != 0 or not ok:
            faults.append(f"{folder}: the printed step, taken as printed ({line}), ended {rc} and the home holds {left}: {said}")
    assert not faults, f"{len(faults)} faults\n" + "\n".join(faults)


def same(path):
    """A path in one form for comparing: Windows takes "/" and "\\" alike, and its letters' case is not kept apart."""
    return os.path.normcase(os.path.normpath(str(path)))


def removals(tmp_path_factory, monkeypatch):
    """Every removal a whole `--apply` makes in Pit Board's home, in order: [(function's name, path under the home)]."""
    home, pb = world(tmp_path_factory.mktemp("count"), monkeypatch)
    seen, real = [], {"remove": os.remove, "rmdir": os.rmdir}

    def note(name):
        def go(path, *a, **kw):
            if str(path).startswith(str(pb) + os.sep) or str(path) == str(pb):
                # one form on every system
                seen.append((name, os.path.relpath(str(path), str(pb)).replace(os.sep, "/")))
            return real[name](path, *a, **kw)
        return go
    with monkeypatch.context() as m:
        m.setattr(os, "remove", note("remove"))
        m.setattr(os, "rmdir", note("rmdir"))
        code, out = run("--apply")
    assert code == 0 and whole(home, pb)[0], out
    return seen


def test_G18_3_P122_each_removal_failed_in_turn_ends_with_last_lines_and_a_step_that_finishes(tmp_path_factory, monkeypatch):
    every = removals(tmp_path_factory, monkeypatch)
    assert len(every) >= 12 and ("remove", "bin/pitboard") in every, every
    faults = []
    for i, (name, rel) in enumerate(every):
        home, pb = world(tmp_path_factory.mktemp(f"fail{i}"), monkeypatch)
        target, real, tops = str(pb / rel), getattr(os, name), os.listdir(pb)

        fired = []

        def fail(path, *a, _real=real, _target=same(target), _fired=fired, **kw):
            if same(path) == _target:       # on Windows uninstall joins "state/api.json" to the home: one form
                _fired.append(str(path))
                raise PermissionError(13, "Permission denied", str(path))
            return _real(path, *a, **kw)
        case = f"{name} of {rel} failed (removal {i + 1} of {len(every)})"
        with monkeypatch.context() as m:
            m.setattr(os, name, fail)
            try:
                code, done = run("--apply")
            except Exception as e:  # noqa: BLE001
                faults.append(f"{case}: --apply ended in {type(e).__name__}: {e}, with none of its last lines")
                continue
        if not fired:
            faults.append(f"{case}: the failure made for it never fired")
            continue
        print(f"{case}: fired on {fired[0]}")
        if code == 0:
            faults.append(f"{case}: the exit is 0")
        for top in sorted(set(tops) - set(os.listdir(pb) if os.path.isdir(pb) else [])):
            if native(f"  gone: ~/.pitboard/{top}") not in done:
                faults.append(f"{case}: the last lines do not say that {top} went: {done}")
        if native("  gone: status line setting in ~/.claude/settings.json") not in done:
            faults.append(f"{case}: the last lines do not say that the status line setting was put back: {done}")
        if rel.replace("/", os.sep) not in done.replace(native("~/.pitboard/"), "") \
                and native("~/.pitboard (") not in done:
            faults.append(f"{case}: the last lines do not name what stayed: {done}")
        line = step_of(done)
        launcher = all(os.path.isfile(pb / r) for r in ("bin/pitboard", "pitboard/launch.py", "pitboard/leave.py"))
        tool = os.path.isfile(pb / "pitboard" / "leave.py")
        if rel not in ("pitboard", "setup-record.json") and not tool:
            faults.append(f"{case}: it went on past the failure: the home's leave.py, which the next run needs, is gone")
        if tool and not line:
            faults.append(f"{case}: a copy of Pit Board that can finish is still there, and the last two lines are not "
                          f"the step with its line to type: {done[-400:]!r}")
        if line and launcher and not names_own(line, pb, "--apply") and "bin/pitboard uninstall --apply" not in line:
            faults.append(f"{case}: the launcher is whole and the step does not name it: {line}")
        if rel not in ("bin/pitboard", "bin", "pitboard/launch.py", "pitboard/leave.py", "pitboard", "setup-record.json") \
                and not launcher:
            faults.append(f"{case}: the launcher did not go last: bin/pitboard is {entry(pb / 'bin' / 'pitboard')}")
        if line:                                                        # the fault is gone: take the step as printed
            rc, said = take(line, home)
            ok, left = whole(home, pb)
            if rc != 0 or not ok:
                faults.append(f"{case}: the printed step, taken as printed ({line}), ended {rc} and the home holds {left}: {said}")
        else:                                                           # nothing that runs is left: said, with the
            ok, left = whole(home, pb)                                  # paths that stay, each named in the census
            rest = [n for n in left if n != "lanes"]
            if not tool and ("nothing of Pit Board's that runs is left" not in done
                             or any(n not in done for n in rest)):
                faults.append(f"{case}: no copy that can finish is left, and the last lines do not say so with what "
                              f"stayed ({rest}): {done[-500:]!r}")
    assert not faults, f"{len(faults)} faults\n" + "\n".join(faults)


def test_G18_3_P122_an_error_uninstall_does_not_know_stops_it_before_anything_changes_and_is_said(tmp_path, monkeypatch):
    """Whatever raises inside the walk of the home: the plan and `--apply` both end with their last lines, `--apply`
    changes nothing, and the same line finishes once the fault is gone."""
    home, pb = world(tmp_path, monkeypatch)
    real = L.count_asks

    def broken(h):
        raise RuntimeError("a fault nobody planned for")
    before = tree(home)
    with monkeypatch.context() as m:
        m.setattr(L, "count_asks", broken)
        plan_code, plan = run()
        code, done = run("--apply")
    assert L.count_asks is real
    for which, c, text in (("the plan", plan_code, plan), ("--apply", code, done)):
        assert c != 0 and "an error it does not know" in text and "RuntimeError" in text and "Traceback" not in text, (which, text)
        assert "Nothing changed." in text and step_of(text), (which, text)
    assert tree(home) == before
    assert names_own(step_of(plan), pb) and names_own(step_of(done), pb, "--apply"), (step_of(plan), step_of(done))
    rc, said = take(step_of(done), home)
    assert rc == 0 and whole(home, pb)[0], said


@pytest.mark.parametrize("where", ("_homes", "registry", "_apart"))
def test_G18_3_P122_an_error_before_the_homes_are_known_still_names_the_copy_that_is_there(tmp_path, monkeypatch, where):
    """The error comes before uninstall has its list of homes, in the plan and then in `--apply` alone: the launcher is
    there, so the step names it and no line says that nothing that runs is left."""
    home, pb = world(tmp_path, monkeypatch)
    real = L._pass

    def broken(*a, **kw):
        raise RuntimeError("a fault nobody planned for")
    before = tree(home)
    for late in (False, True):
        with monkeypatch.context() as m:
            def go(apply, folder, r):
                if apply or not late:
                    m.setattr(L, where, broken)
                return real(apply, folder, r)
            m.setattr(L, "_pass", go)
            code, done = run("--apply")
        assert code != 0 and "Traceback" not in done and done.count("RuntimeError: a fault nobody planned for") == 2, done
        assert "Stopped by an error uninstall does not know; it went no further:\n  RuntimeError: " in done, done
        assert step_of(done) == own_step(pb, "--apply") and "that runs is left" not in done, done
        assert tree(home) == before, done
    rc, said = take(step_of(done), home)
    assert rc == 0 and whole(home, pb)[0], said


def test_G18_3_P122_an_error_it_does_not_know_after_a_removal_says_what_went_and_goes_no_further(tmp_path, monkeypatch):
    """The plan is whole, and the third removal `--apply` makes raises what no line expects: the last lines say what
    went, what stayed and the step, nothing goes after it, and the step finishes as printed."""
    home, pb = world(tmp_path, monkeypatch)
    real, n = L._remove, []

    def third(path, census, apply, label=None):
        if apply:
            n.append(path)
            if len(n) == 3:
                raise RuntimeError("a fault nobody planned for")
            assert len(n) < 3, f"it went on past the error: {path}"
        return real(path, census, apply, label)
    with monkeypatch.context() as m:
        m.setattr(L, "_remove", third)
        code, done = run("--apply")
    assert code != 0 and len(n) == 3 and not os.path.lexists(n[0]) and not os.path.lexists(n[1]), (n, done)
    assert native("  gone: ~/.pitboard/config.json\n") in done and "  gone: status line setting in " in done, done
    assert native("  kept: Pit Board's files in ~/.pitboard (uninstall was stopped there by an error it does not know") in done, done
    assert "Stopped by an error uninstall does not know; it went no further:\n  RuntimeError: " in done, done
    assert step_of(done) == own_step(pb, "--apply"), done
    rc, said = take(step_of(done), home)
    assert rc == 0 and whole(home, pb)[0], said


def test_G18_3_P122_the_json_form_carries_the_stop_and_the_step(tmp_path, monkeypatch):
    home, pb = world(tmp_path, monkeypatch)

    def broken(h):
        raise RuntimeError("a fault nobody planned for")
    with monkeypatch.context() as m:
        m.setattr(L, "count_asks", broken)
        code, out = run("--apply", "--json")
    d = json.loads(out)
    assert code != 0 and d["ok"] is False and d["exit"] == code
    assert "RuntimeError" in d["data"]["stopped"] and names_own(d["data"]["next"], pb, "--apply"), d
