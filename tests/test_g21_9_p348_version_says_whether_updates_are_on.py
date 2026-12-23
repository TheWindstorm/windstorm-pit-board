"""P348 (G21.9): `pitboard version` says whether Claude Code updates Pit Board by itself: on, off, or could not be read.

Seen 2026-12-22: Claude Code leaves automatic update off for a catalog a person adds from GitHub, so who follows the
install lines keeps that day's version, and nothing of Pit Board's said so.

The answer is about the catalog this install came from, in Claude Code's own order: a company's settings, the names
that switch every catalog off, autoUpdate on the catalog's entry in the person's settings, then in Claude Code's list
of catalogs, then the default for its kind. A read that could not be made is never "off". Nothing is written.

Each world is a made home, read in this process; the company's folder is a made one too. Two tests start the real
launcher, which clears the environment (P56), to see that a name set there still counts.
"""
import importlib.util
import json
import os
import re
import subprocess
import sys
import types

import pytest

from conftest import IS_ROOT, unreadable
from pitboard import __version__, cli
from scratch import scratch_env

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PB, CAT = "windstorm-pit-board", "thewindstorm"
TRAFFIC = "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC"
OFF_BY = ("DISABLE_AUTOUPDATER", "DISABLE_UPDATES", TRAFFIC)
FORCE = "FORCE_AUTOUPDATE_PLUGINS"
PLACE = "  type /plugin, open the Marketplaces tab, choose {}"
ON = ["updates on for catalog {}: Claude Code brings a newer Pit Board by itself"]
OFF = ["updates off for catalog {}: no newer Pit Board comes by itself. To switch them on:",
       PLACE + ', choose "Turn on auto-update"']
UNREAD = "updates could not be read for catalog {}: "
SECRET = "made-company-words"


def said_whole(lines, cat=CAT):
    return [ln.format(cat) for ln in lines]


class World:
    def __init__(self, tmp):
        self.home, self.claude, self.company = tmp / "home", tmp / "home" / ".claude", tmp / "company"
        self.plugins = self.claude / "plugins"
        self.settings, self.known = self.claude / "settings.json", self.plugins / "known_marketplaces.json"
        self.sent = self.claude / "remote-settings.json"
        self.plugins.mkdir(parents=True)
        self.install()
        self.catalog()

    def install(self, cat=CAT):
        d = self.plugins / "cache" / cat / PB / __version__
        d.mkdir(parents=True, exist_ok=True)
        (self.plugins / "installed_plugins.json").write_text(json.dumps({"version": 2, "plugins": {
            f"{PB}@{cat}": [{"scope": "user", "installPath": str(d), "version": __version__}]}}))

    def catalog(self, kind="github", cat=CAT, **more):
        self.known.write_text(json.dumps({cat: dict({"source": {"source": kind}, "installLocation": "x"}, **more)}))

    def switch(self, value, **more):
        self.settings.write_text(json.dumps(dict({"extraKnownMarketplaces": {
            CAT: {"source": {"source": "github", "repo": "x/y"}, "autoUpdate": value}}}, **more)))

    def lines(self):
        """The lines on updates, and the lines under them, as `version` prints them."""
        out = cli.cmd_version(None)
        assert out.code == 0
        got = out.message.split("\n")
        first = [i for i, ln in enumerate(got) if ln.startswith("updates ")]
        assert len(first) < 2, got
        under = got[first[0] + 1:] if first else []
        n = next((i for i, ln in enumerate(under) if not ln.startswith("  ")), len(under))
        self.data = out.data.get("updates", "no such field")
        return got[first[0]:first[0] + 1 + n] if first else []

    def unread(self, why, cat=CAT):
        """The third answer, whole, with why; its place; and never one of the other two."""
        got = self.lines()
        assert self.data == "could not be read", got
        flat = " ".join(ln.strip() for ln in got)
        assert flat.startswith(UNREAD.format(cat)) and why in flat, got
        assert flat.endswith("To see the switch: " + PLACE.format(cat).strip()), got
        assert "Turn on" not in flat and SECRET not in flat, got
        return True


@pytest.fixture
def w(tmp_path, monkeypatch):
    world = World(tmp_path)
    monkeypatch.setenv("HOME", str(world.home))
    for k in (*OFF_BY, FORCE, "PITBOARD_HOME", "CLAUDE_CONFIG_DIR"):
        monkeypatch.delenv(k, raising=False)
    if importlib.util.find_spec("pitboard.updates"):       # on the code before this row the line is what is missing
        from pitboard import updates
        monkeypatch.setattr(updates, "company_folder", lambda: str(world.company))
    return world


def test_G21_9_P348_version_says_on_off_or_could_not_be_read(w):
    """The three answers, whole, each beside the others in one world; the JSON says the same; no file changes."""
    assert w.lines() == said_whole(OFF) and w.data == "off"
    w.switch(True)
    before = {p: p.read_bytes() for p in w.claude.rglob("*") if p.is_file()}
    assert w.lines() == said_whole(ON) and w.data == "on"
    assert {p: p.read_bytes() for p in w.claude.rglob("*") if p.is_file()} == before
    w.settings.write_text('{"extraKnownMarketplaces": ')
    assert w.unread("settings.json (JSONDecodeError)")
    assert all(len(ln) <= 100 for ln in said_whole(ON) + said_whole(OFF))


def test_G21_9_P348_the_settings_come_before_the_list_and_the_list_before_the_default(w):
    w.catalog(autoUpdate=True)
    assert w.lines() == said_whole(ON)
    w.switch(False)
    assert w.lines() == said_whole(OFF)
    w.catalog(autoUpdate=False)
    assert w.lines() == said_whole(OFF)
    w.switch(True)
    assert w.lines() == said_whole(ON)
    w.settings.write_text(json.dumps({"extraKnownMarketplaces": {"another": {"autoUpdate": True}, CAT: {}}}))
    assert w.lines() == said_whole(OFF)                      # another catalog's switch is not this one's


@pytest.mark.parametrize("kind", ["github", "git", "url", "directory", "file"])
def test_G21_9_P348_a_catalog_a_person_added_starts_off(w, kind):
    w.catalog(kind)
    assert w.lines() == said_whole(OFF)


def test_G21_9_P348_a_catalog_from_claude_ai_starts_on(w):
    cat = "claudeai-made"
    w.install(cat)
    own = w.plugins / "known_marketplaces_claudeai.json"
    own.write_text(json.dumps({cat: {"source": {"source": "a-kind-of-its-own"}}}))
    assert w.lines() == said_whole(ON, cat) and w.data == "on"
    own.write_text(json.dumps({cat: {"autoUpdate": False}}))
    assert w.lines()[0] == OFF[0].format(cat)
    own.unlink()
    assert w.unread("known_marketplaces_claudeai.json (does not name it)", cat)


@pytest.mark.parametrize("source", [{"source": "a-new-kind"}, {}, "github", None])
def test_G21_9_P348_an_unknown_kind_of_source_is_could_not_be_read(w, source):
    w.known.write_text(json.dumps({CAT: {"source": source}}))
    assert w.unread("known_marketplaces.json (a kind of source not known here)")
    w.switch(True)                                           # where the switch itself is set, the kind is not asked
    assert w.lines() == said_whole(ON)


BROKEN = {
    "the settings are a list": lambda w: w.settings.write_text("[]"),
    "the settings are empty": lambda w: w.settings.write_text(""),
    "the settings are not UTF-8": lambda w: w.settings.write_bytes(b'{"a": "\xff"}'),
    "the settings are a folder": lambda w: w.settings.mkdir(),
    "its catalogs are a list": lambda w: w.settings.write_text('{"extraKnownMarketplaces": []}'),
    "its entry is a word": lambda w: w.settings.write_text(json.dumps({"extraKnownMarketplaces": {CAT: "on"}})),
    "its switch is a word": lambda w: w.switch("true"),
    "its env is a list": lambda w: w.settings.write_text('{"env": ["DISABLE_UPDATES"]}'),
    "the list of catalogs is cut": lambda w: w.known.write_text("{"),
    "the list of catalogs is gone": lambda w: w.known.unlink(),
    "the list does not name it": lambda w: w.known.write_text("{}"),
    "the list's switch is a number": lambda w: w.catalog(autoUpdate=1),
    "a name is set to a word not known": lambda w: w.settings.write_text('{"env": {"DISABLE_UPDATES": "maybe"}}'),
}


@pytest.mark.parametrize("how", BROKEN)
def test_G21_9_P348_a_read_that_could_not_be_made_is_never_off(w, how):
    assert w.lines() == said_whole(OFF)
    BROKEN[how](w)
    assert w.unread(".json (")


@pytest.mark.skipif(IS_ROOT, reason="root reads every file")
@pytest.mark.parametrize("which", ["settings", "known"])
def test_G21_9_P348_a_file_this_account_may_not_open_is_never_off(w, which):
    w.switch(None)
    unreadable(getattr(w, which))
    assert w.unread("(PermissionError)")


def test_G21_9_P348_a_plugin_list_that_cannot_be_read_is_said_and_none_says_nothing(w):
    """With no catalog known by name, the place is named without it. No install from a catalog: nothing to say."""
    listed = w.plugins / "installed_plugins.json"
    listed.write_text("{")
    got = " ".join(ln.strip() for ln in w.lines())
    assert w.data == "could not be read" and got.startswith("updates could not be read: Claude Code's plugin list"), got
    assert got.endswith("open the Marketplaces tab, choose the catalog Pit Board came from"), got
    listed.unlink()
    assert w.lines() == [] and w.data is None


# ---------------------------------------------------------------- the names that switch every catalog off

def by_name(name, where):
    return [f"updates off for every plugin: {name} is set {where}",
            "  to have updates, take it out, then run pitboard version again"]


@pytest.mark.parametrize("road", ["environment", "settings"])
@pytest.mark.parametrize("name,value", [("DISABLE_AUTOUPDATER", "1"), ("DISABLE_UPDATES", "true"), (TRAFFIC, "1"),
                                        (TRAFFIC, "0"), (TRAFFIC, "false")])
def test_G21_9_P348_a_name_that_switches_updates_off_is_named_never_the_menu(w, monkeypatch, road, name, value):
    """Also with the catalog's own switch on: the menu then does not show the switch. FORCE_AUTOUPDATE_PLUGINS=1 takes
    the name's effect away, and no more than that."""
    env = {name: value}
    w.switch(True, **({"env": env} if road == "settings" else {}))
    if road == "environment":
        monkeypatch.setenv(name, value)
    where = "in the environment" if road == "environment" else \
        "in the env part of " + os.path.join("~", ".claude", "settings.json")
    got = " ".join(ln.strip() for ln in w.lines())
    assert got == " ".join(ln.strip() for ln in by_name(name, where)) and w.data == "off"
    assert "/plugin" not in got and "Marketplaces" not in got
    monkeypatch.setenv(FORCE, "0")
    assert w.data == "off" and name in w.lines()[0]
    monkeypatch.setenv(FORCE, "1")
    assert w.lines() == said_whole(ON)
    w.switch(False, **({"env": env} if road == "settings" else {}))
    assert w.lines() == said_whole(OFF)


def test_G21_9_P348_a_name_set_to_nothing_or_to_no_switches_nothing_off(w, monkeypatch):
    w.switch(True)
    for name in OFF_BY:
        monkeypatch.setenv(name, "")
    assert w.lines() == said_whole(ON)
    monkeypatch.setenv("DISABLE_AUTOUPDATER", "0")
    monkeypatch.setenv("DISABLE_UPDATES", "false")
    assert w.lines() == said_whole(ON)
    monkeypatch.setenv("DISABLE_AUTOUPDATER", "1")
    monkeypatch.setenv("DISABLE_UPDATES", "1")
    assert w.lines()[0] == ("updates off for every plugin: DISABLE_AUTOUPDATER and DISABLE_UPDATES are set "
                            "in the environment")


def test_G21_9_P348_the_environment_is_the_one_handed_over(w, monkeypatch):
    """P56: the launcher keeps it aside and drops the names from its own; what was kept aside is what is read."""
    monkeypatch.setitem(sys.modules, "__main__", types.SimpleNamespace(HANDED={TRAFFIC: "0"}))
    assert w.lines()[0] == by_name(TRAFFIC, "in the environment")[0]


def test_G21_9_P348_another_config_folder_is_could_not_be_read(w, monkeypatch, tmp_path):
    """Pit Board reads ~/.claude; a Claude Code that uses another folder has its switch there."""
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "other"))
    assert w.unread("Claude Code uses another config folder here (CLAUDE_CONFIG_DIR)")


@pytest.mark.skipif(any(os.path.isdir(d) for d in ("/etc/claude-code", "/Library/Application Support/ClaudeCode",
                                                   r"C:\Program Files\ClaudeCode")),
                    reason="a company's settings folder is on this computer, and a child reads that one")
@pytest.mark.parametrize("name", OFF_BY)
def test_G21_9_P348_through_the_launcher_a_name_in_the_environment_still_counts(w, name):
    def version(**more):
        env = scratch_env({"HOME": str(w.home), "PATH": os.environ["PATH"], **more})
        r = subprocess.run([sys.executable, "-I", os.path.join(ROOT, "pitboard", "launch.py"), "version"], env=env,
                           capture_output=True, encoding="utf-8", cwd=str(w.home), timeout=60)
        assert (r.returncode, r.stderr) == (0, "")
        return r.stdout.splitlines()
    w.switch(True)
    assert ON[0].format(CAT) in version()
    assert by_name(name, "in the environment")[0] in version(**{name: "1"})
    assert ON[0].format(CAT) in version(**{name: "1", FORCE: "1"})


# ---------------------------------------------------------------- a company's settings

def company_file(w, which, text):
    path = {"one file": w.company / "managed-settings.json", "a folder": w.company / "managed-settings.d" / f"10-{SECRET}.json",
            "sent": w.sent}[which]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


BEARS = {"the switch": {"extraKnownMarketplaces": {CAT: {"autoUpdate": True}}}, "the catalog": {SECRET: {CAT: 1}},
         "the plugin": {"enabledPlugins": {f"{PB}@{CAT}": True}}, "other catalogs": {"extraKnownMarketplaces": {}},
         **{n: {"env": {n: SECRET}} for n in (*OFF_BY, FORCE)}}


@pytest.mark.parametrize("which", ["one file", "a folder", "sent"])
@pytest.mark.parametrize("what", BEARS)
def test_G21_9_P348_a_companys_settings_that_name_it_are_could_not_be_read(w, which, what):
    """Whatever the person's own file says; and nothing of the company's text is shown, its file's name in the folder
    included. The control: a company's file that says nothing on updates leaves the person's answer."""
    w.switch(True)
    path = company_file(w, which, json.dumps({"model": SECRET}))
    assert w.lines() == said_whole(ON)
    path.write_text(json.dumps(BEARS[what]))
    assert w.unread("your organization's settings here (")


@pytest.mark.parametrize("which", ["one file", "a folder", "sent"])
@pytest.mark.parametrize("fault", ["cut", "a list", "a folder in its place", "not opened"])
def test_G21_9_P348_a_companys_settings_that_cannot_be_read_are_said_as_that(w, which, fault):
    w.switch(True)
    path = company_file(w, which, "{}")
    assert w.lines() == said_whole(ON)
    if fault == "a folder in its place":
        path.unlink()
        path.mkdir()
    elif fault == "not opened":
        if IS_ROOT:
            pytest.skip("root reads every file")
        unreadable(path)
    else:
        path.write_text('{"model": "' + SECRET if fault == "cut" else f'["{SECRET}"]')
    assert w.unread("your organization's settings here could not be read (")


def test_G21_9_P348_a_name_a_company_wrote_with_escapes_is_seen(w):
    """JSON may write any letter as a code: the text is searched as it reads, not only as it stands in the file."""
    company_file(w, "one file", '{"\\u0065xtraKnownMarketplaces": {}}')
    assert w.unread("your organization's settings here (")


# ---------------------------------------------------------------- never a failed `version`; the README

def test_G21_9_P348_version_never_fails_by_it(w, monkeypatch):
    """The refresh of the stable copy checks a new launcher by this command's exit code (G21.4)."""
    from pitboard import updates

    def broken(*a, **k):
        raise RuntimeError("made")
    monkeypatch.setattr(updates, "_answer", broken)
    assert w.unread("(RuntimeError)")
    monkeypatch.setattr(updates, "version_lines", broken)
    assert w.lines() == [] and w.data == "could not be read"


def readme():
    with open(os.path.join(ROOT, "README.md"), encoding="utf-8") as f:
        return f.read()


def test_G21_9_P348_the_readmes_install_steps_say_it(w):
    """Between the install lines and the next set of them: Claude Code does not update it by itself, the one step, and
    what `version` does not read. Said once."""
    text = readme()
    steps = text.split("**For every project**", 1)[1].split("**For one project folder only**", 1)[0]
    after = steps.split("claude plugin install windstorm-pit-board@thewindstorm\n```\n", 1)[1].lstrip("\n").split("\n\n")[0]
    assert "Claude Code does not update Pit Board by itself until you do" in after, after
    assert re.search(r'type `/plugin`, open the \*\*Marketplaces\*\* tab, choose `thewindstorm`, and choose the line .*"Turn on auto-update"', after), after
    assert "It does not read" in after and "a Mac profile" in after and "the Windows registry" in after, after
    assert text.count("Turn on auto-update") == 1
