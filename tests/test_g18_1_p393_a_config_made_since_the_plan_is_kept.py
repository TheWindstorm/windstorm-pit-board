"""P393 (G18.1): a config.json that another program makes after setup read its plan is never written over.

Seen 2026-12-23 on Linux at a terminal, with the code of 0.1.8: `pitboard setup --minimal --apply` planned to create
config.json with the defaults and waited at "Press Enter alone to go on". A program wrote a config.json meanwhile. After
Enter the defaults stood there. A backup was made, no line named it, and uninstall took it away too.

Setup now stops there, as it does for the settings file (P381): it names the file and the one step, and the plan of the
next setup keeps it. Each case runs twice: made while the command waits for the person's Enter, and made after that,
just before the write. One more runs at a real terminal device, where the system has one (not on Windows).
"""
import json
import os

import pytest

from conftest import junction, led_to, make_link, unreadable
from pitboard import cli, folder, leave, setup, store
from test_g18_1_p381_what_another_program_wrote_since_the_plan_is_kept import (  # noqa: F401 - `world` is a fixture
    LATER, WAITS, put, run, set_up, text, world)
from test_g18_1_p389_a_link_the_system_does_not_follow_is_named_with_its_step import w  # noqa: F401 - a fixture too

THEIRS = {"their own settings": '{"operator_name": "Sam", "display_tz": "Asia/Tokyo"}\n', "an empty file": "",
          "a file cut in the middle": '{"operator_name": "S'}


def made(home, what):
    home.mkdir(exist_ok=True)
    put(home / "config.json", what)


@pytest.mark.parametrize("when", [WAITS, LATER])
@pytest.mark.parametrize("case", list(THEIRS))
def test_G18_1_P393_a_config_made_since_the_plan_is_kept_and_setup_says_so(world, monkeypatch, case, when):  # noqa: F811
    home, theirs, mine = world.parent.parent / "pb", THEIRS[case], text(model="opus")
    put(world, mine)
    code, out, err = set_up(monkeypatch, when, lambda: made(home, theirs))
    said = " ".join(err.split())
    assert (home / "config.json").read_text(encoding="utf-8") == theirs, (code, out, err)
    assert (code, out) == (6, ""), (code, out, err)
    assert "config.json" in said and "it is there now, and was not when the plan was read" in said, err
    assert err.count("tell the person 1 of 1: ") == 1, err          # P20: one block
    assert "Run setup once more: its plan then reads that file as it is now." in said, err
    assert "the system refused" not in said and not list(home.glob("*.bak-*")), err
    assert world.read_text(encoding="utf-8") == mine and not (home / "statusline.sh").exists(), err
    if when == WAITS:
        assert "Nothing changed." in err and [p.name for p in home.iterdir()] == ["config.json"], err
    taken_off(home, theirs)                                          # the way back the stop names: it is kept there too
    code, out, err = run("setup", "--minimal", "--apply")            # the step it names keeps that file
    assert (home / "config.json").read_text(encoding="utf-8") == theirs, (code, out, err)
    assert "statusline" in json.loads(world.read_text(encoding="utf-8"))["statusLine"]["command"], (code, out, err)
    assert "config.json" not in json.loads((home / leave.SETUP_RECORD).read_text(encoding="utf-8")).get("made", [])
    taken_off(home, theirs)
    assert world.read_text(encoding="utf-8") == mine
    (home / "config.json").unlink()                                  # deleted by the person: setup's record is gone too
    code, out, err = run("uninstall", "--apply")
    assert code == 0 and "Pit Board does not know who made it" in out and "before setup" not in out, (code, out, err)


def taken_off(home, theirs):
    """`uninstall`, its plan and --apply: the file setup did not make is kept, by name, and so is the home."""
    for argv in (["uninstall"], ["uninstall", "--apply"]):
        code, out, err = run(*argv)
        kept = [ln for ln in out.split("\n") if ln.strip().startswith("kept: ") and "config.json" in ln]
        assert code == 0 and len(kept) == 1 and "yours" in kept[0], (code, out, err)
        assert "is named above; it is yours" in " ".join(out.split()), out
    assert [p.name for p in home.iterdir()] == ["config.json"], list(home.iterdir())
    assert (home / "config.json").read_text(encoding="utf-8") == theirs


@pytest.mark.parametrize("when", [WAITS, LATER])
@pytest.mark.parametrize("leads", ["to a file", "to nothing"])
def test_G18_1_P393_a_link_made_since_the_plan_counts_as_there(world, monkeypatch, tmp_path, leads, when):  # noqa: F811
    home, other = world.parent.parent / "pb", tmp_path / "theirs.json"
    if leads == "to a file":
        put(other, THEIRS["their own settings"])
    make_link(str(other), str(tmp_path / "probe"))                   # skips where this account may make none

    def change():
        home.mkdir(exist_ok=True)
        os.symlink(other, home / "config.json")
    code, out, err = set_up(monkeypatch, when, change)
    assert code == 6 and "it is there now, and was not when the plan was read" in " ".join(err.split()), (code, err)
    assert run("uninstall", "--apply")[0] == 0 and led_to(home / "config.json") == str(other)
    assert (other.read_text(encoding="utf-8") if other.exists() else None) == (
        THEIRS["their own settings"] if leads == "to a file" else None) and not list(home.glob("*.bak-*"))


@pytest.mark.parametrize("stands", ["a link to nothing", "a junction to nothing", "a file"])
def test_G18_1_P393_nothing_is_written_through_a_link_to_nothing_where_the_create_follows_it(
        world, monkeypatch, tmp_path, stands):  # noqa: F811
    """Seen 2026-12-23 on Windows 11 and Windows 10: a create that must fail over any file (O_EXCL) follows a link to
    nothing there and makes the file it names, and a rename refuses the link as it refuses a file. Here os.open and
    os.rename answer as Windows does, and what stands there is made at the last moment: right before the file itself."""
    home, other, real, move = world.parent.parent / "pb", tmp_path / "theirs.json", os.open, os.rename
    made_now, rmdir = [], os.rmdir

    def rmdir_as_windows(path, *a, **k):         # Windows' takes a junction itself away, whatever it leads to
        return os.unlink(path) if os.path.islink(path) else rmdir(path, *a, **k)
    if stands == "a junction to nothing" and os.name != "nt":
        monkeypatch.setattr(os, "rmdir", rmdir_as_windows)

    def theirs():
        if not made_now:
            made_now.append(1)
            if stands == "a file":
                put(home / "config.json", "mine\n")
            elif stands == "a junction to nothing":              # made to a folder, which goes then
                os.mkdir(other)
                junction(other, home / "config.json")
                os.rmdir(other)
            else:
                make_link(str(other), str(home / "config.json"))

    def as_windows(path, flags, *a, **k):
        if flags & os.O_EXCL and os.path.basename(str(path)) == "config.json":
            theirs()
        return real(os.path.realpath(path) if flags & os.O_EXCL and os.path.islink(path) else path, flags, *a, **k)

    def moved(src, dst, **k):
        if os.path.basename(str(dst)) == "config.json":
            theirs()
            if os.name != "nt" and os.path.lexists(dst):
                raise FileExistsError(17, "File exists", src, None, dst)
        return move(src, dst, **k)
    monkeypatch.setattr(os, "open", as_windows)
    monkeypatch.setattr(os, "rename", moved)
    monkeypatch.setattr(leave, "_CREATE_FOLLOWS", True, raising=False)
    code, out, err = run("setup", "--minimal", "--apply")
    assert made_now and not os.path.lexists(other), "Pit Board wrote through the person's link"
    assert code == 6 and "it is there now, and was not when the plan was read" in " ".join(err.split()), (code, err)
    assert not list(home.glob("*.tmp")) and not list(home.glob("*.bak-*"))
    for after in ("the stop", "uninstall"):
        assert after == "the stop" or run("uninstall", "--apply")[0] == 0
        assert os.path.lexists(home / "config.json"), f"{after} took what the person put there"
        if stands == "a file":
            assert (home / "config.json").read_text(encoding="utf-8") == "mine\n"
        else:
            assert led_to(home / "config.json") == str(other)


def test_G18_1_P393_the_file_is_made_by_the_one_create_that_fails_over_any_file(world, monkeypatch):  # noqa: F811
    """Another program's file made between any look and the create itself: the create fails, and that is said."""
    home, theirs, real = world.parent.parent / "pb", THEIRS["their own settings"], leave.write_new

    def then(path, *a, **k):
        if os.path.basename(path).startswith("config.json"):
            made(home, theirs)
        return real(path, *a, **k)
    monkeypatch.setattr(leave, "write_new", then)
    code, out, err = run("setup", "--minimal", "--apply")
    assert code == 6 and "it is there now, and was not when the plan was read" in " ".join(err.split()), (code, err)
    assert (home / "config.json").read_text(encoding="utf-8") == theirs and not list(home.glob("*.bak-*")), err


DEFAULTS_AS_WRITTEN = json.dumps(store.DEFAULTS, indent=2) + "\n"


def test_G18_1_P393_uninstall_keeps_what_an_earlier_setup_wrote_its_defaults_over(world):  # noqa: F811
    """A home as 0.1.6 and 0.1.7's code leave it: Pit Board's defaults in config.json, which the record does not name
    as made, and the person's own text in the backup alone, which no line named."""
    home, bak = world.parent.parent / "pb", "config.json.bak-20261223-12110"
    run("setup", "--minimal", "--apply")
    rec = json.loads((home / leave.SETUP_RECORD).read_text(encoding="utf-8"))
    rec["made"].remove("config.json")
    put(home / leave.SETUP_RECORD, json.dumps(rec))
    texts = {bak + "1": THEIRS["their own settings"], bak + "2": THEIRS["a file cut in the middle"], bak + "3": "",
             bak + "4": '{"another": 1}\n', bak + "5": "[]\n", bak + "6": text(display_tz="UTC")}
    for name, what in {**texts, bak + "7": DEFAULTS_AS_WRITTEN, bak + "8": '\ufeff{"wake": "off"}'}.items():
        put(home / name, what)
    back = unreadable(home / (bak + "6"))
    for argv in (["uninstall"], ["uninstall", "--apply"]):
        code, out, err = run(*argv)
        rows = [ln.strip() for ln in out.split("\n") if "config.json" in ln]
        assert code == 0 and [n for n in sorted(texts) if any(n in r and r.startswith("kept: ") for r in rows)] == sorted(
            texts), (code, out, err)
        assert "is named above; it is yours" in " ".join(out.split()), out
    back()
    assert {p.name: p.read_text(encoding="utf-8") for p in home.iterdir()} == texts          # the two defaults went


def test_G18_1_P393_the_defaults_uninstall_knows_are_the_ones_setup_writes():
    """One text for every release from 0.1.0 on. Where a release changes them, the earlier ones stay known too."""
    assert leave.CONFIG_DEFAULTS == store.DEFAULTS


@pytest.mark.parametrize("when", [WAITS, LATER])
def test_G18_1_P393_setup_for_one_folder_keeps_it_too(world, monkeypatch, tmp_path, when):  # noqa: F811
    """That road plans the home after the Enter, before its first write: a file made before that is kept, one made
    after it stops setup, which takes back what it did in the folder and in the home."""
    home, theirs, work = world.parent.parent / "pb", THEIRS["their own settings"], tmp_path / "work"
    work.mkdir()
    listed = [False]

    def claude(argv, *a, **k):
        listed[0] = argv[1] == "install"
        return True, ""
    monkeypatch.setattr(folder, "_claude", claude)
    monkeypatch.setattr(folder, "installed_here", lambda *a: listed[0])
    monkeypatch.setattr(leave, "claude", lambda argv, *a, **k: claude(argv) + (False,))
    monkeypatch.setattr(leave, "listed_after", lambda *a: False)
    if when == WAITS:
        made(home, theirs)
        folder.apply(str(work), home=str(home), sessions=[])
        assert (work / ".claude" / "settings.local.json").exists()
    else:
        real = setup.apply

        def then(items, *a, **k):
            made(home, theirs)
            return real(items, *a, **k)
        monkeypatch.setattr(setup, "apply", then)
        with pytest.raises(RuntimeError, match="config.json: it is there now, and was not when the plan was read"):
            folder.apply(str(work), home=str(home), sessions=[])
        assert not (work / ".claude").exists(), list(work.rglob("*"))
    assert (home / "config.json").read_text(encoding="utf-8") == theirs and not list(home.glob("*.bak-*"))
    rec = json.loads((home / leave.SETUP_RECORD).read_text(encoding="utf-8")) if when == WAITS else {}
    assert "config.json" not in rec.get("made", [])
    taken_off(home, theirs)


@pytest.mark.parametrize("theirs", [None, DEFAULTS_AS_WRITTEN, '{"display_tz": "UTC"}'],
                         ids=["this run's own", "another program's, with the same bytes", "changed after this run made it"])
def test_G18_1_P393_a_setup_that_fails_later_takes_back_only_the_config_it_made(w, monkeypatch, theirs):  # noqa: F811
    """P391: the home goes back to what it was; a config.json that another program made or changed meanwhile stays."""
    config, real_new, real_write, late = w.pb / "config.json", leave.write_new, leave.write_settings, []

    def new(path, *a, **k):                                          # it is made just before the create
        if theirs == DEFAULTS_AS_WRITTEN and os.path.basename(path).startswith("config.json"):   # Windows: beside it first
            put(config, theirs)
        return real_new(path, *a, **k)

    def write(path, *a, **k):                                        # the folder's status line, after the home, is refused
        if os.path.basename(path) != "settings.local.json" or late:
            return real_write(path, *a, **k)
        late.append(config.exists())
        if theirs:
            put(config, theirs)
        raise PermissionError(13, "Permission denied", str(path))
    monkeypatch.setattr(leave, "write_new", new)
    monkeypatch.setattr(leave, "write_settings", write)
    code, out, err = run("setup", "--folder", str(w.lane), "--apply")
    assert late == ([] if theirs == DEFAULTS_AS_WRITTEN else [True]), (late, err)     # this run had made it by then
    assert code == 6 and "; undone" in " ".join(err.split()) and not (w.lane / ".claude" / "pitboard-folder.json").exists(), (code, err)
    if theirs == DEFAULTS_AS_WRITTEN:                                # and the step, as setup for the account says it
        said = " ".join(err.split())
        assert f"undone: {leave._short(str(config))} changed since its plan was read. {setup.PLAN_ANEW}" in said, err
    if theirs is None:
        assert not w.pb.exists(), list(w.pb.iterdir())
        return
    assert config.read_text(encoding="utf-8") == theirs and "Pit Board's home stays" in err, (code, err)
    assert sorted(p.name for p in w.pb.iterdir()) == ["config.json", leave.SETUP_RECORD], err


@pytest.mark.skipif(os.name == "nt", reason="Windows gives a test no terminal device of this kind")
def test_G18_1_P393_at_a_real_terminal_a_config_made_before_the_enter_stays(world, monkeypatch):  # noqa: F811
    from test_g18_1_p28_own_eyes import at_terminal
    monkeypatch.delenv("PITBOARD_HOME")
    home, theirs = world.parent.parent / ".pitboard", THEIRS["their own settings"]
    _, after, code, asked = at_terminal(["setup", "--minimal", "--apply"], b"\n", lambda: made(home, theirs))[:4]
    assert asked and (home / "config.json").read_text(encoding="utf-8") == theirs, (code, after)
    assert code == 6 and "Nothing changed." in "\n".join(after), (code, after)
    assert cli.store.config_fault(str(home / "config.json")) is None
