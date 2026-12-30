"""P380 (G4.5): a time zone setting that names no zone is said with the deadline it did not decide, and by `version`.

Seen 2026-12-23 on Linux: with a display_tz in config.json that names no zone, a deadline typed as a day and an hour
was taken in the computer's own zone, and neither `add`, the board nor `pitboard version` said so.
"""
import io
import json
import sys

import pytest

from conftest import NO_CLAUDE_PATH
from pitboard import cli, timefmt

NOWHERE = "Nowhere/Such_Place"
BY = {"display_tz": "display_tz in config.json", "PITBOARD_TZ": "PITBOARD_TZ", "TZ": "TZ"}


@pytest.fixture(params=sorted(BY))
def world(request, tmp_path, monkeypatch):
    if timefmt._zoneinfo("America/New_York") is None:
        pytest.skip("this Python has no time zone list: P185's tests")
    home = tmp_path / "home"
    (home / ".claude").mkdir(parents=True)
    (home / ".pitboard").mkdir(mode=0o700)
    for k in ("PITBOARD_HOME", "PITBOARD_TZ", "TZ", "CLAUDE_CODE_SESSION_ID", "NO_COLOR", "CLAUDE_CONFIG_DIR",
              "COLUMNS"):
        monkeypatch.delenv(k, raising=False)
    for k, v in (("HOME", str(home)), ("USERPROFILE", str(home)), ("PATH", NO_CLAUDE_PATH),
                 ("PITBOARD_MACHINE", "studio-1"), ("PITBOARD_LANE", "studio")):
        monkeypatch.setenv(k, v)

    def ask(zone):
        """The one setting under test names this zone."""
        if request.param == "display_tz":
            (home / ".pitboard" / "config.json").write_text(json.dumps({"display_tz": zone}))
        else:
            monkeypatch.setenv(request.param, zone)
    return request.param, ask


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    code = cli.main(list(argv), stdout=out, stderr=err)
    assert code == 0, err.getvalue()
    return " ".join(out.getvalue().split())


def test_G4_5_P380_add_update_the_board_and_version_say_the_zone_that_was_not_read_and_the_one_in_use(world):
    which, ask = world
    if which == "TZ" and sys.platform == "win32":
        pytest.skip("on Windows TZ decides nothing")
    ask(NOWHERE)
    tz = timefmt.zone(None if which == "TZ" else NOWHERE)
    kept = timefmt.whole(timefmt.parse_deadline("2030-07-04 17:00", tz), tz)
    assert "5:00 PM" in kept
    kept = f"The deadline kept is {kept}, read in that zone."
    said = f"The zone asked for by {BY[which]}, {NOWHERE}, was not read on this computer."
    for text in (run("add", "--title", "Go?", "--suggested", "yes", "--deadline", "2030-07-04 17:00"),
                 run("update", "A1", "--deadline", "2030-07-04")):
        assert kept in text and said in text, text
    for typed in ("+2h", "2030-07-04T17:00:00Z", "none"):                  # no zone decides these
        assert "was not read" not in run("update", "A1", "--deadline", typed), typed
    assert f"time zone: {BY[which]} names {NOWHERE}, which is not read here; " in run("version")
    assert f"The time zone {NOWHERE} is not read on this machine: it has no such zone." in run("board", "--plain")


def test_G4_5_P380_nothing_is_said_of_a_zone_that_is_read(world):
    _, ask = world
    ask("America/New_York")
    text = run("add", "--title", "Go?", "--suggested", "yes", "--deadline", "2030-07-04 17:00")
    assert "The deadline kept" not in text, text
    assert "time zone:" not in run("version") and "The time zone" not in run("board", "--plain")


def test_G4_5_P380_two_settings_are_told_apart(world, monkeypatch):
    """The environment wins over config.json, and either over TZ: the one that decides is the one named."""
    which, ask = world
    ask(NOWHERE)
    if which != "PITBOARD_TZ":
        monkeypatch.setenv("PITBOARD_TZ", "America/New_York")               # it decides, and it is read
        assert "time zone:" not in run("version")
        monkeypatch.setenv("PITBOARD_TZ", "Not/A_Zone")
        assert "time zone: PITBOARD_TZ names Not/A_Zone, which is not read here; " in run("version")
