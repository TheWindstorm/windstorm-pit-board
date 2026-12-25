"""P133 (#213, G18.3), its part (b): a home that no list, record, variable or status line setting uninstall reads leads
to. Uninstall never says "nothing of Pit Board is here" without saying which home it looked at, and that a home
PITBOARD_HOME named is found only with the variable set. No new read is added: the promise is of the words.

Seen 2026-11-26 on the local head for 0.1.5, and again 2026-12-20 in a made home on Linux on the released 0.1.5 and on
0.1.6's release head: a home made with PITBOARD_HOME set, holding one open ask, and `pitboard uninstall --apply` run
without the variable said "nothing of Pit Board is here", exit 0, with that home still there."""
import json

import pytest

from pitboard import folder as F, leave as L
from test_g21_4_p134_a_homes_own_copy_acts_for_its_home import NOTHING
from test_g21_4_p23_the_uninstalls_reads import run

@pytest.fixture
def world(tmp_path, monkeypatch):
    """A home of its own: Pit Board's asks in a home only PITBOARD_HOME named, nothing set up, no plugin list."""
    home = tmp_path / "home"
    (home / ".claude").mkdir(parents=True)
    (home / ".claude" / "settings.json").write_text(json.dumps({"theme": "dark"}))
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("COLUMNS", "500")
    monkeypatch.setenv("PITBOARD_LANE", "alpha")
    for k in ("CLAUDE_CODE_SESSION_ID", "CLAUDE_CONFIG_DIR", "XDG_CONFIG_HOME", "PITBOARD_LAUNCH_HOME"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(F, "sessions_in", lambda folder, ps_lines=None, cwd_of=None: [])
    monkeypatch.setattr(L, "LOCK_WAIT_SECONDS", 0.3)
    other = home / "other-pb"
    monkeypatch.setenv("PITBOARD_HOME", str(other))
    assert run("add", "--title", "Merge?", "--suggested", "yes")[0] == 0
    monkeypatch.delenv("PITBOARD_HOME")
    return home, other


def files(d):
    return sorted(str(p.relative_to(d)) for p in d.rglob("*"))


@pytest.mark.parametrize("apply", [True, False], ids=["--apply", "the plan"])
def test_G18_3_P133_a_home_only_pitboard_home_led_to_is_never_said_as_nothing_here_alone(world, apply):
    home, other = world
    before = files(other)
    code, said = run("uninstall", *(["--apply"] if apply else []))
    assert files(other) == before, said                     # no new read: that home is not found, nor changed
    assert code == 0, said
    if NOTHING in said:
        assert f"{NOTHING} in {L._short(L.default_home())}" in said, said      # which home it looked at
        assert "a home PITBOARD_HOME named is found only with that variable set" in said, said


def test_G18_3_P133_with_the_variable_set_that_home_is_found(world, monkeypatch):
    """The control: the same plan, with the variable as it was when the home was made."""
    home, other = world
    monkeypatch.setenv("PITBOARD_HOME", str(other))
    code, said = run("uninstall")
    assert NOTHING not in said and "other-pb" in said, said
