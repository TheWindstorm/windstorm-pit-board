"""P255 (G4.5, issue 403): on Windows, a zone whose name needs no time zone list is read, by whichever setting asks.

Seen 2026-12-09 on Windows with python.org's Python, which has no time zone list: with TZ set to UTC, EST5EDT or
PST8PDT, or PITBOARD_TZ set to UTC, times were shown in Windows' own zone with a note that the zone was not read.

Off Windows the platform's name and Windows' conversion are stood in for; on Windows kernel32 itself converts.
"""
import io
import json
import re
import sys
from datetime import datetime, timedelta, timezone

import pytest

from conftest import NO_CLAUDE_PATH
from pitboard import cli, timefmt

REAL = sys.platform
REAL_WINDOWS = REAL == "win32"
IANA = {"Eastern Standard Time": "America/New_York", "Central Standard Time": "America/Chicago",
        "Mountain Standard Time": "America/Denver", "Pacific Standard Time": "America/Los_Angeles",
        None: "Asia/Tokyo"}                      # None: the made machine's own zone, which no form below names
# the form, then what noon in it is in UTC on 4 July and on 15 January, and its label
FORMS = [("UTC", "12:00", "12:00", "UTC+0"), ("Etc/UTC", "12:00", "12:00", "UTC+0"),
         ("EST5EDT", "16:00", "17:00", "ET"), ("CST6CDT", "17:00", "18:00", "CT"), ("MST7MDT", "18:00", "19:00", "MT"),
         ("PST8PDT", "19:00", "20:00", "PT"), ("EST5", "17:00", "17:00", "UTC-5"),
         ("<+0530>-5:30", "06:30", "06:30", "UTC+5:30")]
OTHER = ("America/Los_Angeles", "Nowhere/Such_Place", "CET-1CEST", "EST5EDT,M3.2.0,M11.1.0", "EST", "X5", "ABC99")


class StandIn:
    """Windows' conversion for one of its zones, by zoneinfo's rules (as P185's tests have it)."""

    def __init__(self, key):
        from zoneinfo import ZoneInfo
        self.key, self._z = key or "Tokyo Standard Time", ZoneInfo(IANA[key])
        self.std = datetime(2026, 1, 15, 12, tzinfo=self._z).utcoffset()

    def to_local(self, utc):
        return utc.replace(tzinfo=timezone.utc).astimezone(self._z).replace(tzinfo=None, fold=0)

    def to_utc(self, wall):
        return wall.replace(tzinfo=self._z, fold=0).astimezone(timezone.utc).replace(tzinfo=None)


@pytest.fixture(params=["TZ", "PITBOARD_TZ", "display_tz"])
def ask(request, tmp_path, monkeypatch):
    """A Windows whose Python has no time zone list, and the one setting under test."""
    home = tmp_path / "home"
    (home / ".claude").mkdir(parents=True)
    (home / ".pitboard").mkdir(mode=0o700)
    for k in ("PITBOARD_HOME", "PITBOARD_TZ", "TZ", "CLAUDE_CODE_SESSION_ID", "NO_COLOR", "CLAUDE_CONFIG_DIR",
              "COLUMNS"):
        monkeypatch.delenv(k, raising=False)
    for k, v in (("HOME", str(home)), ("USERPROFILE", str(home)), ("PATH", NO_CLAUDE_PATH),
                 ("PITBOARD_MACHINE", "studio-1"), ("PITBOARD_LANE", "studio")):
        monkeypatch.setenv(k, v)
    if not REAL_WINDOWS:
        try:
            made = {key: StandIn(key) for key in IANA}
        except Exception:  # noqa: BLE001              # this system has no time zone list to stand in with
            pytest.skip("the stand-in needs a time zone list and this system has none")
        monkeypatch.setattr(timefmt, "_windows_source", lambda key=None: made[key])
        monkeypatch.setattr(timefmt, "_system_zone_name", lambda: None)
    monkeypatch.setattr(timefmt, "_zoneinfo", lambda name: None)

    def set_to(form):
        if request.param == "display_tz":
            (home / ".pitboard" / "config.json").write_text(json.dumps({"display_tz": form}))
        else:
            monkeypatch.setenv(request.param, form)
        if not REAL_WINDOWS:
            monkeypatch.setattr(timefmt.sys, "platform", "win32")
        try:
            return timefmt.zone(None if request.param == "TZ" else form), \
                timefmt.zone_note(None if request.param == "TZ" else form), \
                timefmt.unread_zone(None if request.param == "TZ" else form)
        finally:
            if not REAL_WINDOWS:
                monkeypatch.setattr(timefmt.sys, "platform", REAL)
    return set_to


@pytest.mark.parametrize("form,july,january,label", FORMS, ids=[re.sub(r"\W+", "-", f[0]).strip("-") for f in FORMS])
def test_G4_5_P255_a_form_that_needs_no_list_is_read_at_each_dates_own_offset(ask, form, july, january, label):
    tz, note, unread = ask(form)
    got = [timefmt.parse_deadline(f"{day} 12:00", tz)[11:16] for day in ("2026-07-04", "2026-01-15")]
    assert got == [july, january], got
    assert timefmt.whole("2026-07-04T12:00:00.000Z", tz).endswith(" " + label)
    assert note is None and unread is None, (note, unread)


@pytest.mark.parametrize("form", OTHER, ids=[re.sub(r"\W+", "-", f).strip("-") for f in OTHER])
def test_G4_5_P255_any_other_name_falls_back_to_windows_own_zone_and_is_said(ask, form):
    tz, note, unread = ask(form)
    assert isinstance(tz, timefmt.WindowsZone) and tz.source.key == timefmt._windows_source().key, tz
    assert f"The time zone {form} is not read on this Windows" in note and unread == form


def test_G4_5_P255_a_repeated_hour_in_a_rule_is_shown_with_its_own_offset(ask):
    tz, _, _ = ask("PST8PDT")
    at = [timefmt.contract.parse_ts(f"2026-11-01T{h}:30:00.000Z").astimezone(tz) for h in ("08", "09")]
    assert [(t.hour, t.utcoffset()) for t in at] == [(1, timedelta(hours=-7)), (1, timedelta(hours=-8))]


@pytest.mark.skipif(not REAL_WINDOWS, reason="the whole command with Windows' own conversion: the Windows leg")
def test_G4_5_P255_on_windows_itself_add_keeps_the_deadline_in_the_zone_asked_for(ask):
    ask("PST8PDT")
    out, err = io.StringIO(), io.StringIO()
    assert cli.main(["add", "--title", "Go?", "--suggested", "yes", "--deadline", "2030-07-04 12:00"], stdout=out,
                    stderr=err) == 0, err.getvalue()
    assert "was not read" not in out.getvalue(), out.getvalue()
    out = io.StringIO()
    cli.main(["show", "A1"], stdout=out, stderr=err)
    assert "12:00 PM PT" in out.getvalue(), out.getvalue()
