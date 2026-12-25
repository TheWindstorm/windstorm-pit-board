"""P349 (G18.1): setup's own line for Claude Code's automatic update of the catalog Pit Board came from.

Seen 2026-12-22: Claude Code leaves automatic update off for a catalog a person adds, and with `"autoUpdate": true` on
the catalog's entry in the person's settings each plugin with a newer release moved by itself within minutes.

`setup --minimal` shows the line and changes nothing; `--apply`, the person's yes to that plan, writes that one switch,
the backup first; `--no-auto-update` leaves it. Uninstall puts back which of the three it was (not there, false, true),
leaves a change of the person's, and leaves the switch on, and says so, where another plugin of the same catalog is
installed or Claude Code's list could not be read. Each of these goes through the whole `pitboard uninstall` here.

Every world is a made home with a made install of this tree in Claude Code's plugin cache.
"""
import io
import json
import os
import shutil
import stat

import pytest

from claude_list import LIST
from conftest import IS_ROOT, NO_CLAUDE_PATH, make_link, native, stand_in_claude, unreadable
from pitboard import __version__, cli
from pitboard import leave as L
from pitboard import setup as S
from pitboard import updates

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PB, CAT = "windstorm-pit-board", "thewindstorm"
KNOWN, KEY = "extraKnownMarketplaces", f"{PB}@{CAT}"
SOURCE = {"source": "github", "repo": "TheWindstorm/windstorm-pit-stop"}
OTHER = {"another": {"source": {"source": "github", "repo": "x/y"}, "autoUpdate": False}}
MINE = {"statusLine": {"type": "command", "command": "echo mine", "padding": 1}, "model": "x"}
NAMES = ("DISABLE_AUTOUPDATER", "DISABLE_UPDATES", "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC", "FORCE_AUTOUPDATE_PLUGINS")
ITEM = "Claude Code's automatic update"
DOES = "Claude Code will then install new releases of this catalog's plugins by itself"
FLAG = "--no-auto-update"
TURN_OFF = 'type /plugin, open the Marketplaces tab, choose thewindstorm, choose "Turn off auto-update"'
# what stood on the catalog's entry before setup: the key itself not there, no entry, an entry with no switch, false, true
STANDS = {"no key": None, "no entry": OTHER, "no switch": {CAT: {"source": SOURCE}, **OTHER},
          "false": {CAT: {"source": SOURCE, "autoUpdate": False}, **OTHER},
          "true": {CAT: {"source": SOURCE, "autoUpdate": True}, **OTHER}}
WRITES = [k for k in STANDS if k != "true"]


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    code = cli.main(list(argv), stdout=out, stderr=err)
    return code, out.getvalue() + err.getvalue()


def flat(text):
    return " ".join(text.split())


class World:
    def __init__(self, tmp):
        self.home, self.company = tmp / "home", tmp / "company"
        self.claude, self.pb = self.home / ".claude", self.home / ".pitboard"
        self.plugins = self.claude / "plugins"
        self.file, self.known = self.claude / "settings.json", self.plugins / "known_marketplaces.json"
        self.list = self.plugins / "installed_plugins.json"
        self.at = self.plugins / "cache" / CAT / PB / __version__
        for d in ("bin", "pitboard", "hooks", ".claude-plugin"):
            shutil.copytree(os.path.join(ROOT, d), str(self.at / d), ignore=shutil.ignore_patterns("__pycache__"))
        self.installed()
        self.known.write_text(json.dumps({CAT: {"source": SOURCE, "installLocation": "x"}}))

    def installed(self, *more):
        self.list.write_text(json.dumps({"version": 2, "plugins": dict(
            {KEY: [{"scope": "user", "installPath": str(self.at), "version": __version__}]},
            **{n: [{"scope": "user", "installPath": "x", "version": "1"}] for n in more})}))

    def stands(self, stand, **more):
        d = dict(MINE, **({} if STANDS[stand] is None else {KNOWN: STANDS[stand]}), **more)
        self.file.write_text(json.dumps(d, indent=4) + "\n")          # the person's own layout
        return self.file.read_bytes()

    def read(self):
        return json.loads(self.file.read_text())

    def entry(self):
        return self.read().get(KNOWN, {}).get(CAT)

    def edit(self, change):
        d = self.read()
        change(d)
        self.file.write_text(json.dumps(d, indent=2) + "\n")

    def backups(self):
        return sorted(p for p in self.claude.iterdir() if p.name.startswith("settings.json.bak-"))

    def files(self):
        return {str(p): p.read_bytes() for p in self.home.rglob("*") if p.is_file()}

    def item(self, said):
        """The plan's or the apply's own lines for the switch, in one line; None where there is no such item."""
        lines = said.split("\n")
        at = [i for i, ln in enumerate(lines) if ln.split(". ", 1)[-1].startswith(ITEM + ":") and ln[:1].isdigit()]
        assert len(at) < 2, said
        if not at:
            return None
        n = next(i for i in range(at[0] + 1, len(lines)) if not lines[i].startswith("   "))
        return flat(" ".join(lines[at[0] + 1:n]))

    def set_up(self, *more):
        code, said = run("setup", "--minimal", "--apply", *more)
        assert code == 0, said
        return said

    def leave(self, code=0):
        """Uninstall's plan, which changes nothing, then uninstall. Its rows on the switch, in both."""
        before = self.files()
        _, plan = run("uninstall")
        assert self.files() == before, plan
        got, said = run("uninstall", "--apply")
        assert got == code, said
        rows = [[ln for ln in text.split("\n") if f": automatic update for catalog {CAT} in " in ln]
                for text in (plan, said)]
        assert [r.replace("would go", "gone") for r in rows[0]] == rows[1], (plan, said)
        return said, rows[1]


@pytest.fixture
def w(tmp_path, monkeypatch):
    world = World(tmp_path)
    bindir = tmp_path / "bin"
    bindir.mkdir()
    stand_in_claude(bindir, "#!/usr/bin/env python3\n" + LIST + "as_claude_code_does()\n")
    monkeypatch.setenv("HOME", str(world.home))
    monkeypatch.setenv("PATH", f"{bindir}{os.pathsep}{NO_CLAUDE_PATH}")
    monkeypatch.setenv("COLUMNS", "300")
    for k in (*NAMES, "PITBOARD_HOME", "PITBOARD_LANE", "CLAUDE_CODE_SESSION_ID", "CLAUDE_CONFIG_DIR", "NO_COLOR"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(updates, "company_folder", lambda: str(world.company))
    getattr(L, "_FOUND", {}).clear()
    return world


# ------------------------------------------------------------------ setup

@pytest.mark.parametrize("stand", WRITES)
def test_G18_1_P349_setup_switches_updates_on_after_the_yes_and_uninstall_puts_back_what_stood(w, stand):
    """The whole road. The plan has the line and changes nothing. --apply writes the one switch, for this catalog alone.
    One backup holds the file as setup found it. Uninstall puts the file back byte for byte."""
    was = w.stands(stand)
    files = w.files()
    code, plan = run("setup", "--minimal")
    assert code == 0 and w.files() == files, plan
    line = w.item(plan)
    assert line and line.startswith("switch on for catalog thewindstorm (") and DOES in line and FLAG in line, plan
    assert ("by your choice or left so by an earlier uninstall" in " ".join(line.split())) == (stand == "false"), plan
    said = w.set_up()
    d = w.read()
    assert d[KNOWN] == dict(STANDS[stand] or {}, **{CAT: {"source": SOURCE, "autoUpdate": True}}), said
    assert "statusline" in d["statusLine"]["command"] and d["model"] == "x"
    assert w.item(said).startswith("switched on for catalog thewindstorm"), said
    bak, = w.backups()
    assert bak.read_bytes() == was
    assert json.loads(w.known.read_text()) == {CAT: {"source": SOURCE, "installLocation": "x"}}
    assert f"updates on for catalog {CAT}" in run("version")[1]
    said, rows = w.leave()
    assert w.file.read_bytes() == was and "byte for byte" in said, said
    back = "put back to false, as before setup" if stand == "false" else "put back as before setup: not set there"
    assert rows == [native(f"  gone: automatic update for catalog {CAT} in ~/.claude/settings.json ({back})")], said


def test_G18_1_P349_a_switch_that_is_on_is_left_and_uninstall_says_nothing_of_it(w):
    was = w.stands("true")
    said = w.set_up()
    assert w.item(said) == "keep (already on for catalog thewindstorm)", said
    assert w.entry() == {"source": SOURCE, "autoUpdate": True}
    said, rows = w.leave()
    assert w.file.read_bytes() == was and rows == [], said


@pytest.mark.parametrize("stand", STANDS)
def test_G18_1_P349_the_flag_leaves_the_switch_as_it_is(w, stand):
    was = w.stands(stand)
    code, plan = run("setup", "--minimal", FLAG)
    assert code == 0 and w.item(plan) == "left as it is, as --no-auto-update asks", plan
    w.set_up(FLAG)
    assert w.read().get(KNOWN) == STANDS[stand]
    said, rows = w.leave()
    assert w.file.read_bytes() == was and rows == [], said


def test_G18_1_P349_the_flag_is_for_the_account_and_minimal_is_the_only_road(w):
    """A plain `pitboard setup` is no road for a person: refused, nothing changed, so it carries no line."""
    before = w.files()
    code, said = run("setup", "--folder", str(w.home), FLAG)
    assert code == 2 and FLAG in said and w.files() == before, said
    code, said = run("setup", "--apply")
    assert code == 2 and "--minimal" in said and w.files() == before, said


def test_G18_1_P349_what_the_person_must_hear_names_the_switch(w):
    """P28: with no terminal the block is the last thing printed; it never says one setting where there are two."""
    w.stands("no key")
    said = flat(w.set_up())
    assert "Pit Board's setup sets two Claude Code settings for your account" in said, said
    assert f"switches on Claude Code's automatic update for the plugin catalog {CAT}" in said, said
    assert "install new releases of this catalog's plugins by itself" in said and FLAG in said, said


def test_G18_1_P349_a_second_setup_never_records_its_own_true_as_what_stood_before(w):
    was = w.stands("no switch")
    w.set_up()
    said = w.set_up()
    assert w.item(said) == "keep (already on for catalog thewindstorm)" and len(w.backups()) == 1, said
    w.edit(lambda d: d["statusLine"].update(command="echo another"))     # then setup writes the status line anew
    w.set_up()
    assert w.entry()["autoUpdate"] is True
    said, rows = w.leave()
    assert w.entry() == {"source": SOURCE} and len(rows) == 1 and "byte for byte" not in said, said
    assert w.read()["statusLine"]["command"] == "echo another" and json.loads(was)[KNOWN] == w.read()[KNOWN], said


@pytest.mark.parametrize("off", ["false", "taken out"])
def test_G18_1_P349_a_switch_the_person_put_off_after_setup_is_never_put_on_again(w, off):
    w.stands("no switch")
    w.set_up()
    w.edit(lambda d: d[KNOWN][CAT].update(autoUpdate=False) if off == "false" else d[KNOWN][CAT].pop("autoUpdate"))
    was = w.file.read_bytes()
    _, plan = run("setup", "--minimal")
    said = w.set_up()
    want = "left as it is: it was switched off after Pit Board's setup had switched it on to switch it on: type /plugin, "
    assert all((w.item(t) or "").startswith(want) and "Turn on auto-update" in w.item(t) for t in (plan, said)), said
    assert w.file.read_bytes() == was, said
    w.leave()
    assert w.entry() == json.loads(was)[KNOWN][CAT]              # and after uninstall Pit Board is a stranger again:
    w.installed()                                                # a new setup asks anew, by its plan
    w.set_up()
    assert w.entry()["autoUpdate"] is True


@pytest.mark.parametrize("since", ["nothing wrote the file since", "another tool wrote the file since", "no record of the file"])
def test_G18_1_P349_a_home_an_earlier_setup_made_gets_the_switch_alone(w, since):
    """The road of everybody who has Pit Board already: the status line is set, only the switch is written. The person's
    own status line, which only the first record or the wrapper holds, still comes back at uninstall."""
    was = w.stands("no key")
    w.set_up(FLAG)
    if since != "nothing wrote the file since":
        w.edit(lambda d: d.update(enabledPlugins={KEY: True}))
    if since == "no record of the file":
        rp = w.pb / "setup-record.json"
        rec = json.loads(rp.read_text())
        rec.pop("files")
        rp.write_text(json.dumps(rec))
    found = w.file.read_bytes()
    code, plan = run("setup", "--minimal")
    assert code == 0 and "keep (already points at the wrapper)" in plan and w.item(plan).startswith("switch on"), plan
    said = w.set_up()
    assert w.entry() == {"source": SOURCE, "autoUpdate": True}, said
    assert found in [b.read_bytes() for b in w.backups()], said           # its own backup, true to what it found
    assert "sets one Claude Code setting" not in flat(said) and "own files only" not in flat(said), said
    said, rows = w.leave()
    d = w.read()
    assert d.pop("enabledPlugins", None) == (None if since == "nothing wrote the file since" else {KEY: True})
    assert d["statusLine"]["command"] == "echo mine" and KNOWN not in d and d["model"] == "x", said
    if since == "nothing wrote the file since":
        assert w.file.read_bytes() == was
    assert len(rows) == 1 and "  gone: automatic update" in rows[0], said


def test_G18_1_P349_a_file_setup_made_new_goes_again(w):
    assert not w.file.exists()
    said = w.set_up()
    assert w.entry()["autoUpdate"] is True and w.backups() == [], said
    said, rows = w.leave()
    assert not w.file.exists() and len(rows) == 1, said


def test_G18_1_P349_a_write_between_the_two_of_setup_has_a_backup_of_its_own(w, monkeypatch):
    """The two writes share one backup only where nothing wrote the file between them."""
    w.stands("no key")
    real, seen = L.write_settings, []

    def then_another(path, data, mode=0o600):
        real(path, data, mode)
        if not seen:
            seen.append(1)
            w.edit(lambda d: d.update(added="between"))
            seen.append(w.file.read_bytes())
    monkeypatch.setattr(L, "write_settings", then_another)
    w.set_up()
    monkeypatch.undo()
    assert w.read()["added"] == "between" and w.entry()["autoUpdate"] is True
    assert len(w.backups()) == 2 and seen[1] in [b.read_bytes() for b in w.backups()]


def test_G18_1_P349_a_change_between_the_plan_and_the_write_is_kept(w):
    """Read anew at the write: what another program put there since the plan stays, and a switch put on since is kept."""
    w.stands("no key")
    w.set_up(FLAG)

    def off():                                                    # off, and never by setup on: its record holds no switch
        w.edit(lambda d: d[KNOWN][CAT].update(autoUpdate=False))
        rec = w.home / ".pitboard" / "setup-record.json"
        rec.write_text(json.dumps({k: v for k, v in json.loads(rec.read_text()).items() if k != "auto_update"}))
    items = S.plan_minimal()
    w.edit(lambda d: d.update(added="since"))
    S.apply(items)
    assert w.read()["added"] == "since" and w.entry()["autoUpdate"] is True
    off()
    items = S.plan_minimal()
    w.edit(lambda d: d[KNOWN][CAT].update(autoUpdate=True))
    was = w.file.read_bytes()
    assert S.apply(items) == [] and w.file.read_bytes() == was
    off()
    items = S.plan_minimal()
    w.file.write_text("{")
    with pytest.raises(S.Stopped):
        S.apply(items)
    assert w.file.read_text() == "{"


def test_G18_1_P349_with_both_steps_a_change_made_while_setup_waits_is_kept_and_both_are_written(w, monkeypatch):
    """P381 with the switch: the look after the Enter is for the status line's step and passes the switch."""
    w.stands("no key")
    real, rule = cli._own_eyes, {"deny": ["Read(./private/**)"]}

    def waits(*a):
        got = real(*a)
        w.edit(lambda d: d.update(permissions=rule))
        w.newer = w.file.read_bytes()
        return got
    monkeypatch.setattr(cli, "_own_eyes", waits)
    said = w.set_up()
    d = w.read()
    assert d["permissions"] == rule and "statusline" in d["statusLine"]["command"], said
    assert w.entry()["autoUpdate"] is True and "what it holds now is kept" in said, said
    w.leave()
    assert w.file.read_bytes() == w.newer


@pytest.mark.skipif(os.name == "nt", reason="Windows has no such modes (P349: darwin, linux)")
@pytest.mark.parametrize("neighbour", [False, True])
def test_G18_1_P349_the_mode_and_the_backup_follow_the_rules_of_the_status_line(w, neighbour):
    """P26, P347: the file keeps its mode, its backup is 600, and uninstall never leaves the file more open."""
    w.stands("no key")
    os.chmod(str(w.file), 0o640)
    w.set_up(FLAG)
    w.set_up()
    assert stat.S_IMODE(w.file.stat().st_mode) == 0o640
    assert {stat.S_IMODE(b.stat().st_mode) for b in w.backups()} == {0o600}
    os.chmod(str(w.file), 0o600)
    if neighbour:
        w.installed(f"other@{CAT}")
    w.leave()
    assert stat.S_IMODE(w.file.stat().st_mode) == 0o600


# ------------------------------------------------------------------ where setup writes nothing, each said

def _set(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


LEFT = {
    "the plugin list is cut": (lambda w, m: w.list.write_text("{"), "could not be read: Claude Code's plugin list"),
    "the catalogs are cut": (lambda w, m: w.known.write_text("{"), "known_marketplaces.json (JSONDecodeError)"),
    "the catalogs are gone": (lambda w, m: w.known.unlink(), "known_marketplaces.json (does not name it)"),
    "no source": (lambda w, m: w.known.write_text(json.dumps({CAT: {"autoUpdate": False}})), "a kind of source not known"),
    "a new kind of source": (lambda w, m: w.known.write_text(json.dumps({CAT: {"source": {"source": "new"}}})),
                             "a kind of source not known"),
    "its catalogs are a list": (lambda w, m: w.edit(lambda d: d.update({KNOWN: []})), f"its {KNOWN} is no object"),
    "a name in the environment": (lambda w, m: m.setenv("DISABLE_UPDATES", "1"),
                                  "updates are off for every plugin: DISABLE_UPDATES is set in the environment"),
    "a name in the settings": (lambda w, m: w.edit(lambda d: d.update(env={"DISABLE_AUTOUPDATER": "1"})),
                               "updates are off for every plugin: DISABLE_AUTOUPDATER is set in the env part of"),
    "a company's settings": (lambda w, m: _set(w.company / "managed-settings.json", json.dumps({KNOWN: {}})),
                             "your organization's settings here"),
    "a company's settings, not read": (lambda w, m: _set(w.company / "managed-settings.json", "{"),
                                       "your organization's settings here could not be read"),
}


@pytest.mark.parametrize("how", LEFT)
def test_G18_1_P349_where_it_cannot_tell_or_another_has_a_say_nothing_is_written_and_it_is_said(w, monkeypatch, how):
    w.stands("no key")
    LEFT[how][0](w, monkeypatch)
    was = w.read().get(KNOWN)
    code, plan = run("setup", "--minimal")
    assert code == 0 and w.item(plan).startswith("left as it is: ") and LEFT[how][1] in w.item(plan), plan
    known = w.known.read_bytes() if w.known.exists() else None
    code, said = run("setup", "--minimal", "--apply")
    assert w.item(said) == w.item(plan) and w.read().get(KNOWN) == was, said
    assert (w.known.read_bytes() if w.known.exists() else None) == known
    assert "auto_update" not in json.loads((w.pb / "setup-record.json").read_text()), said
    assert "automatic update for the plugin catalog" not in flat(said), said


def test_G18_1_P349_with_no_install_from_a_catalog_there_is_no_line(w):
    w.stands("no key")
    w.list.unlink()
    code, plan = run("setup", "--minimal")
    assert code == 0 and w.item(plan) is None, plan


@pytest.mark.skipif(IS_ROOT, reason="root reads every file")
def test_G18_1_P349_a_settings_file_that_cannot_be_read_stops_setup_with_nothing_written(w):
    w.stands("no key")
    unreadable(w.file)
    code, said = run("setup", "--minimal", "--apply")
    assert code == 6 and "Nothing changed." in said and not w.pb.exists(), said


def test_G18_1_P349_a_settings_file_that_is_a_link_is_not_written_for_it_and_that_is_said(w):
    """The status line still goes through the link (P144); the switch does not."""
    w.stands("no key")
    target = w.home / "dots.json"
    os.rename(str(w.file), str(target))
    make_link(str(target), str(w.file))
    code, plan = run("setup", "--minimal")
    assert code == 0 and w.item(plan).startswith("left as it is: your settings file is a link"), plan
    said = w.set_up()
    assert KNOWN not in json.loads(target.read_text()) and "statusline" in target.read_text(), said
    assert w.item(said) == w.item(plan) and w.file.is_symlink()


def test_G18_1_P349_a_file_that_became_a_link_since_the_plan_is_not_written(w):
    w.stands("no key")
    w.set_up(FLAG)
    items = S.plan_minimal()
    target = w.home / "dots.json"
    os.rename(str(w.file), str(target))
    make_link(str(target), str(w.file))
    was = target.read_bytes()
    with pytest.raises(S.Stopped):
        S.apply(items)
    assert target.read_bytes() == was and w.file.is_symlink()


def test_G18_1_P349_a_settings_file_of_another_account_stops_setup_and_that_is_said(w, monkeypatch):
    was = w.stands("no key")
    monkeypatch.setattr(L, "_theirs", lambda path: str(path) == str(w.file))
    code, said = run("setup", "--minimal", "--apply")
    assert code == 6 and "is another account's" in said and "Nothing changed." in said, said
    assert w.file.read_bytes() == was and not w.pb.exists()


# ------------------------------------------------------------------ uninstall

@pytest.mark.parametrize("stand", WRITES)
def test_G18_1_P349_where_another_tool_wrote_the_file_since_the_switch_alone_goes_back(w, stand):
    w.stands(stand)
    w.set_up()
    w.edit(lambda d: d.update(added="since"))
    said, rows = w.leave()
    d = w.read()
    assert d.get(KNOWN) == STANDS[stand] and d["added"] == "since" and d["statusLine"]["command"] == "echo mine", said
    assert len(rows) == 1 and "byte for byte" not in said, said


@pytest.mark.parametrize("change", ["false", "taken out", "the entry gone"])
def test_G18_1_P349_a_change_of_the_persons_stays(w, change):
    w.stands("no switch")
    w.set_up()
    w.edit({"false": lambda d: d[KNOWN][CAT].update(autoUpdate=False),
            "taken out": lambda d: d[KNOWN][CAT].pop("autoUpdate"), "the entry gone": lambda d: d[KNOWN].pop(CAT)}[change])
    left = w.entry()
    said, rows = w.leave()
    assert w.entry() == left, said
    assert (["  kept: " in r and "changed since setup: left as it is" in r for r in rows]
            == ([True] if change == "false" else [])), said                 # nothing to say where it is as before setup


def test_G18_1_P349_a_key_the_person_added_to_the_entry_stays(w):
    w.stands("no key")
    w.set_up()
    w.edit(lambda d: d[KNOWN][CAT].update(mine=1))
    w.leave()
    assert w.entry() == {"source": SOURCE, "mine": 1}


# Claude Code's next session after setup copies the switch into its own list of catalogs, and the copy counts where the
# settings hold no word (seen 2026-12-22 on six computers of ours): what its list holds at the undo, and what must stand
COPY = {"on": {"autoUpdate": True}, "off": {"autoUpdate": False}, "no word": {}}


def claude_copies(w, word):
    w.known.write_text(json.dumps({CAT: dict({"source": SOURCE, "installLocation": "x"}, **word)}))
    return w.known.read_bytes()


@pytest.mark.parametrize("since", [False, True], ids=["as setup wrote it", "written since"])
@pytest.mark.parametrize("stand", ["no key", "no entry", "no switch"])
def test_G18_1_P349_where_claude_codes_own_copy_says_on_the_undo_says_off_in_words_and_why(w, stand, since):
    """No word stood there, so taking ours out would leave the copy's: updates would stay on."""
    w.stands(stand)
    w.set_up()
    if since:
        w.edit(lambda d: d.update(added="since"))
    copy = claude_copies(w, COPY["on"])
    said, rows = w.leave()
    d = w.read()
    assert d[KNOWN] == dict(STANDS[stand] or {}, **{CAT: {"source": SOURCE, "autoUpdate": False}}), said
    assert d["statusLine"] == MINE["statusLine"] and w.known.read_bytes() == copy       # its own list: never written
    assert len(rows) == 1 and "  gone: " in rows[0] and "set to off" in rows[0] and "own copy" in rows[0], said
    assert "as they were before setup" in rows[0] and "byte for byte" not in said, said
    assert updates._answer(CAT) == (updates.OFF, [])                                       # as Claude Code reads it


@pytest.mark.parametrize("copy", ["off", "no word"])
@pytest.mark.parametrize("stand", WRITES)
def test_G18_1_P349_where_the_copy_does_not_say_on_the_undo_leaves_what_stood(w, stand, copy):
    was = w.stands(stand)
    w.set_up()
    claude_copies(w, COPY[copy])
    said, rows = w.leave()
    assert w.file.read_bytes() == was and len(rows) == 1, said


def test_G18_1_P349_where_false_stood_there_the_copy_changes_nothing(w):
    was = w.stands("false")
    w.set_up()
    claude_copies(w, COPY["on"])
    said, rows = w.leave()
    assert w.file.read_bytes() == was and "put back to false, as before setup" in rows[0], said


@pytest.mark.parametrize("fault", ["not JSON", "a list", "the entry is no object", "the word is neither"])
def test_G18_1_P349_where_the_copy_could_not_be_read_no_word_is_left_and_that_is_said_with_the_step(w, fault):
    was = w.stands("no switch")
    w.set_up()
    w.known.write_text({"not JSON": "{", "a list": "[]", "the entry is no object": json.dumps({CAT: 1}),
                        "the word is neither": json.dumps({CAT: {"source": SOURCE, "autoUpdate": "yes"}})}[fault])
    said, rows = w.leave()
    assert w.file.read_bytes() == was, said
    assert len(rows) == 1 and "could not be read" in rows[0] and TURN_OFF in rows[0], said


def test_G18_1_P349_a_run_after_one_that_left_the_word_off_does_not_call_it_the_persons_change(w, monkeypatch):
    w.stands("no key")
    w.set_up()
    claude_copies(w, COPY["on"])
    path = os.environ["PATH"]
    monkeypatch.setenv("PATH", NO_CLAUDE_PATH)
    run("uninstall", "--apply")
    assert w.entry() == {"source": SOURCE, "autoUpdate": False}
    monkeypatch.setenv("PATH", path)
    for word in ("on", "off"):                                # before and after Claude Code's next session read it
        claude_copies(w, COPY[word])
        code, said = run("uninstall")
        assert "changed since setup" not in said and w.entry()["autoUpdate"] is False, said


def test_G18_1_P349_a_switch_put_off_in_claude_codes_menu_is_said_as_off_and_stays(w):
    w.stands("no switch")
    w.set_up()
    w.edit(lambda d: d[KNOWN][CAT].update(autoUpdate=False))
    claude_copies(w, COPY["off"])
    said, rows = w.leave()
    assert w.entry()["autoUpdate"] is False and "  kept: " in rows[0], said
    assert "off, as updates were before setup: left as it is" in rows[0], said


def test_G18_1_P349_a_new_file_setup_made_holds_only_the_word_off_where_the_copy_says_on(w):
    w.set_up()
    claude_copies(w, COPY["on"])
    said, _ = w.leave()
    assert w.read() == {KNOWN: {CAT: {"source": SOURCE, "autoUpdate": False}}}, said


def test_G18_1_P349_with_the_persons_own_status_line_put_back_by_hand_the_switch_still_goes(w):
    w.stands("false")
    w.set_up()
    w.edit(lambda d: d["statusLine"].update(command="echo mine"))
    said, rows = w.leave()
    assert w.entry()["autoUpdate"] is False and len(rows) == 1, said


@pytest.mark.parametrize("stand", WRITES)
@pytest.mark.parametrize("wrote", [False, True], ids=["as setup wrote it", "written since"])
def test_G18_1_P349_with_a_neighbour_of_the_catalog_the_switch_stays_on_and_the_step_is_said(w, stand, wrote):
    """The status line still goes back; a plugin of another catalog is no neighbour."""
    w.stands(stand)
    w.set_up()
    w.installed(f"other@{CAT}")
    if wrote:
        w.edit(lambda d: d.update(added="since"))
    said, rows = w.leave()
    d = w.read()
    assert d[KNOWN][CAT] == {"source": SOURCE, "autoUpdate": True} and d["statusLine"]["command"] == "echo mine", said
    assert len(rows) == 1 and "  kept: " in rows[0] and f"stays on: other@{CAT} is installed too" in rows[0], said
    assert TURN_OFF in rows[0] and flat(said).count(TURN_OFF) == 2, said            # the row, and what the person must hear
    assert not (w.pb / "setup-record.json").exists(), said                   # a whole leave, not a stopped one


def test_G18_1_P349_a_plugin_of_another_catalog_or_an_empty_entry_is_no_neighbour(w):
    was = w.stands("no key")
    w.set_up()
    w.installed("other@another")
    d = json.loads(w.list.read_text())
    d["plugins"][f"gone@{CAT}"] = []
    w.list.write_text(json.dumps(d))
    w.leave()
    assert w.file.read_bytes() == was


UNREAD = {"cut": "{", "empty": "", "a list": "[]", "no plugins in it": "{}", "its plugins are a list": '{"plugins": []}',
          "a neighbour of another shape": json.dumps({"plugins": {f"other@{CAT}": "yes"}})}


@pytest.mark.parametrize("fault", UNREAD)
def test_G18_1_P349_with_the_list_unread_the_switch_stays_on_and_a_later_run_puts_it_back(w, fault):
    w.stands("no key")
    w.set_up()
    w.list.write_text(UNREAD[fault])
    _, said = run("uninstall", "--apply")
    row, = [ln for ln in said.split("\n") if f"  kept: automatic update for catalog {CAT} in " in ln]
    assert "stays on: whether another plugin of that catalog is installed could not be read" in row, said
    assert TURN_OFF in row and w.entry()["autoUpdate"] is True, said
    assert w.read()["statusLine"]["command"] == "echo mine", said


def test_G18_1_P349_after_an_unread_list_is_put_right_the_next_run_finishes(w):
    w.stands("no key")
    w.set_up()
    w.list.write_text("{")
    code, said = run("uninstall", "--apply")
    assert code == 11 and w.entry()["autoUpdate"] is True, said
    w.installed()
    said, rows = w.leave()
    assert KNOWN not in w.read() and len(rows) == 1, said


def test_G18_1_P349_a_run_after_one_that_did_not_finish_says_nothing_false(w, monkeypatch):
    """The switch went back, the plugin could not be taken off: the next run does not call that the person's change."""
    was = w.stands("no key")
    w.set_up()
    path = os.environ["PATH"]
    monkeypatch.setenv("PATH", NO_CLAUDE_PATH)
    run("uninstall", "--apply")
    assert w.file.read_bytes() == was
    monkeypatch.setenv("PATH", path)
    code, said = run("uninstall", "--apply")
    assert "changed since setup" not in said and w.file.read_bytes() == was, said


def test_G18_1_P349_a_switch_that_could_not_be_put_back_is_said_and_the_next_run_does_it(w, monkeypatch):
    w.stands("no key")
    w.set_up()
    w.edit(lambda d: d["statusLine"].update(command="echo mine"))
    real = os.replace

    def refused(src, dst, *a, **k):
        if str(dst) == str(w.file):
            raise PermissionError(13, "Permission denied (planted)", str(dst))
        return real(src, dst, *a, **k)
    with monkeypatch.context() as m:
        m.setattr(os, "replace", refused)
        code, said = run("uninstall", "--apply")
    assert code == 11 and "could not be written (PermissionError)" in said and w.entry()["autoUpdate"] is True, said
    assert (w.pb / "setup-record.json").exists()
    code, said = run("uninstall", "--apply")
    assert KNOWN not in w.read(), said


def test_G18_1_P349_through_a_link_made_since_setup_the_switch_goes_back_in_the_file_it_leads_to(w):
    """As the status line's own entry (P144): what setup wrote is taken out where it stands now, and the link stays."""
    w.stands("no switch")
    w.set_up()
    w.edit(lambda d: d.update(added="since"))
    target = w.home / "dots.json"
    os.rename(str(w.file), str(target))
    make_link(str(target), str(w.file))
    said, rows = w.leave()
    assert json.loads(target.read_text())[KNOWN] == STANDS["no switch"] and w.file.is_symlink() and len(rows) == 1, said


def test_G18_1_P349_a_record_whose_part_on_the_switch_is_no_list_of_setups_stops_setup(w):
    """P23: setup adds to no record it cannot read whole."""
    w.stands("no key")
    w.set_up(FLAG)
    rp = w.pb / "setup-record.json"
    rp.write_text(json.dumps(dict(json.loads(rp.read_text()), auto_update=[{"path": 1}])))
    was = w.files()
    code, said = run("setup", "--minimal", "--apply")
    assert code == 6 and 'its "auto_update" is not a list of what setup writes there' in said and w.files() == was, said


def test_G18_1_P349_a_home_of_two_that_wrote_the_switch_puts_it_back(w, monkeypatch, tmp_path):
    """P139: two homes set the same file up in turn; the file ends as it was before the first."""
    was = w.stands("false")
    w.set_up()
    monkeypatch.setenv("PITBOARD_HOME", str(tmp_path / "two"))
    w.set_up()
    said, rows = w.leave()
    assert w.file.read_bytes() == was and len(rows) == 1, said


# ------------------------------------------------------------------ the README, version's step

def test_G18_1_P349_the_readme_says_it_where_setup_is_described():
    with open(os.path.join(ROOT, "README.md"), encoding="utf-8") as f:
        text = f.read()
    para = next(p for p in text.split("\n\n") if p.startswith("Then, in a new Claude Code session, `pitboard setup --minimal`"))
    assert "Claude Code will then install new releases of that catalog's plugins by itself" in para, para
    assert "`--no-auto-update` leaves it as it is" in para, para
    un = text.split("\n## Uninstall", 1)[1]
    assert "Turn off auto-update" in un and "stays on" in un


def test_G18_1_P349_version_names_the_switch_where_it_hands_the_setup_step(w):
    """P114: the step version hands for something else names all that it changes."""
    w.stands("no key")
    w.set_up(FLAG)
    if os.name == "nt":
        pytest.skip("version hands that step for a mode, which Windows has not (P349: darwin, linux)")
    os.chmod(str(w.pb / "state"), 0o777)
    code, said = run("version")
    assert code == 0 and f"  {ITEM}: switched on for catalog {CAT}\n" in said, said
