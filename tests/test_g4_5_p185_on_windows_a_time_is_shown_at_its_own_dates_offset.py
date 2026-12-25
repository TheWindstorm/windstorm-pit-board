"""P185 (G4.5, issue 252): on Windows every time is shown at the offset that held on its own date.

Seen 2026-12-04 on Windows 11 with Python 3.14 and TZ not set: Windows' Python has no time zone list (zoneinfo cannot
load America/New_York, no tzdata), so Pit Board fell back to TODAY's offset, fixed, named in Windows' own words. A
stored 2026-07-04T16:00Z showed "Jul 4 11:00 AM Eastern Standard Time"; it was 12:00 PM EDT (FALSE, an hour off).

The cure, as ruled (the smaller one): Windows' own conversion for the machine's zone, by kernel32; the label ET (CT,
MT, PT) where the zone is a US one, else the offset from UTC (UTC+1), as G4.5 says; no zone rules shipped. A zone
asked for by name that this Windows cannot read is said once, on the board.

The first tests run on every system as a Windows with no time zone list, with Windows' conversion stood in for by
the same rules (zoneinfo here); the last run only on the Windows leg, with kernel32 itself.
"""
import io
import json
import os
import sys
import time
from datetime import datetime, timedelta, timezone

import pytest

from conftest import NO_CLAUDE_PATH
from pitboard import cli, contract, timefmt


class StandIn:
    """Windows' conversion for one zone, stood in for by zoneinfo's rules (Linux and macOS have them)."""

    def __init__(self, key, iana):
        from zoneinfo import ZoneInfo
        self.key, self._z = key, ZoneInfo(iana)
        self.std = datetime(2026, 1, 15, 12, tzinfo=self._z).utcoffset()

    def to_local(self, utc):         # a SYSTEMTIME has no fold: the second of a repeated hour reads as the first
        return utc.replace(tzinfo=timezone.utc).astimezone(self._z).replace(tzinfo=None, fold=0)

    def to_utc(self, wall):
        return wall.replace(tzinfo=self._z, fold=0).astimezone(timezone.utc).replace(tzinfo=None)


@pytest.fixture
def windows(monkeypatch):
    """A Windows with no time zone list, TZ not set, in December, its zone US Eastern."""
    from zoneinfo import ZoneInfoNotFoundError
    try:
        eastern = StandIn("Eastern Standard Time", "America/New_York")
    except ZoneInfoNotFoundError:                                # this system has no time zone list
        pytest.skip("the stand-in needs zoneinfo's rules and this system has none; "
                    "on Windows, test_G4_5_P185_on_windows_itself_kernel32_shows_each_time_at_its_own_dates_offset "
                    "is this leg's own")
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.delenv("TZ", raising=False)
    real = timefmt._zoneinfo
    monkeypatch.setattr(timefmt, "_zoneinfo", lambda name: None)       # no tzdata: no name is read
    monkeypatch.setattr(timefmt, "_system_zone_name", lambda: None)    # no /etc/localtime on Windows
    monkeypatch.setattr(time, "timezone", 18000)                       # what Windows' Python reads in December
    monkeypatch.setattr(time, "altzone", 14400)
    monkeypatch.setattr(time, "daylight", 1)
    monkeypatch.setattr(time, "tzname", ("Eastern Standard Time", "Eastern Daylight Time"))
    dec = time.struct_time((2026, 12, 4, 20, 0, 0, 4, 338, 0))
    monkeypatch.setattr(time, "localtime", lambda *a: dec)
    monkeypatch.setattr(timefmt, "_windows_source", lambda key=None: eastern, raising=False)
    return monkeypatch, real


def test_G4_5_P185_issue_252_on_windows_each_time_is_shown_at_its_own_dates_offset(windows):
    tz = timefmt.zone()
    assert timefmt.whole("2026-07-04T16:00:00.000Z", tz) == "Sat Jul 4 2026 12:00 PM ET"     # EDT, seen 11:00 AM
    assert timefmt.whole("2026-03-20T16:00:00.000Z", tz) == "Fri Mar 20 2026 12:00 PM ET"    # EDT, seen 11:00 AM
    assert timefmt.whole("2026-12-04T01:00:00.000Z", tz) == "Thu Dec 3 2026 8:00 PM ET"      # EST, right before too
    assert timefmt.whole("2026-03-08T06:59:00.000Z", tz) == "Sun Mar 8 2026 1:59 AM ET"      # the last minute of EST
    assert timefmt.whole("2026-03-08T07:00:00.000Z", tz) == "Sun Mar 8 2026 3:00 AM ET"      # the first of EDT
    now = datetime(2026, 7, 4, 18, 0, tzinfo=timezone.utc)
    assert timefmt.show("2026-07-04T16:00:00.000Z", tz, now=now) == "12:00 PM ET"
    # a deadline typed in the zone is stored at its own date's offset too
    assert timefmt.parse_deadline("2026-07-04 12:00", tz) == "2026-07-04T16:00:00.000Z"
    assert timefmt.parse_deadline("2026-12-04 20:00", tz) == "2026-12-05T01:00:00.000Z"
    assert timefmt.parse_deadline("2026-07-04", tz) == "2026-07-04T21:00:00.000Z"


def test_G4_5_P185_a_repeated_hour_is_shown_once_each_way_with_its_own_offset(windows):
    tz = timefmt.zone()
    first = contract.parse_ts("2026-11-01T05:30:00.000Z").astimezone(tz)
    second = contract.parse_ts("2026-11-01T06:30:00.000Z").astimezone(tz)
    assert (first.hour, first.minute, first.fold) == (1, 30, 0) and first.utcoffset() == timedelta(hours=-4)
    assert (second.hour, second.minute, second.fold) == (1, 30, 1) and second.utcoffset() == timedelta(hours=-5)
    assert contract.ts_of(second) == "2026-11-01T06:30:00.000Z"
    assert timefmt.label(first) == timefmt.label(second) == "ET"


def test_G4_5_P185_a_zone_that_is_not_a_us_one_is_named_by_its_offset(windows):
    monkeypatch, _ = windows
    berlin = StandIn("W. Europe Standard Time", "Europe/Berlin")
    monkeypatch.setattr(timefmt, "_windows_source", lambda key=None: berlin, raising=False)
    tz = timefmt.zone()
    assert timefmt.whole("2026-07-04T16:00:00.000Z", tz) == "Sat Jul 4 2026 6:00 PM UTC+2"
    assert timefmt.whole("2026-01-15T16:00:00.000Z", tz) == "Thu Jan 15 2026 5:00 PM UTC+1"


@pytest.mark.parametrize("key,iana,july,jan", [
    ("Central Standard Time", "America/Chicago", "11:00 AM CT", "10:00 AM CT"),
    ("Mountain Standard Time", "America/Denver", "10:00 AM MT", "9:00 AM MT"),
    ("Pacific Standard Time", "America/Los_Angeles", "9:00 AM PT", "8:00 AM PT"),
])
def test_G4_5_P185_the_other_us_zones_say_their_own_label(windows, key, iana, july, jan):
    monkeypatch, _ = windows
    monkeypatch.setattr(timefmt, "_windows_source", lambda key=None, z=StandIn(key, iana): z, raising=False)
    tz = timefmt.zone()
    assert timefmt.whole("2026-07-04T16:00:00.000Z", tz).endswith(july)
    assert timefmt.whole("2026-01-15T16:00:00.000Z", tz).endswith(jan)


def test_G4_5_P185_a_zone_asked_for_by_name_that_windows_cannot_read_is_said_once_on_the_board(windows, tmp_path):
    monkeypatch, _ = windows
    assert timefmt.zone_note() is None                                  # TZ not set: nothing to say
    monkeypatch.setenv("TZ", "America/New_York")
    note = timefmt.zone_note()
    assert note and "America/New_York is not read on this Windows" in note
    assert timefmt.whole("2026-07-04T16:00:00.000Z", timefmt.zone()) == "Sat Jul 4 2026 12:00 PM ET"  # Windows' zone
    for asked in ("America/New_York", "Europe/Paris"):                 # asked by name, as display_tz or PITBOARD_TZ
        assert timefmt.whole("2026-07-04T16:00:00.000Z", timefmt.zone(asked)) == "Sat Jul 4 2026 12:00 PM ET", asked
    assert timefmt.zone_note("Europe/Paris").startswith("The time zone Europe/Paris is not read")  # PITBOARD_TZ too
    home = tmp_path / "home"
    (home / ".claude").mkdir(parents=True)
    for k, v in (("HOME", str(home)), ("USERPROFILE", str(home)), ("PATH", NO_CLAUDE_PATH),
                 ("PITBOARD_MACHINE", "studio-1"), ("PITBOARD_LANE", "studio")):
        monkeypatch.setenv(k, v)
    for k in ("PITBOARD_HOME", "PITBOARD_TZ", "CLAUDE_CODE_SESSION_ID", "NO_COLOR", "CLAUDE_CONFIG_DIR", "COLUMNS"):
        monkeypatch.delenv(k, raising=False)
    out, err = io.StringIO(), io.StringIO()
    cli.main(["add", "--title", "Go?", "--suggested", "yes"], stdout=io.StringIO(), stderr=io.StringIO())   # P337: a lane
    cli.main(["board", "--plain"], stdout=out, stderr=err)
    said = out.getvalue() + err.getvalue()
    assert said.count("is not read on this Windows") == 1, said


def test_G4_5_P185_elsewhere_nothing_is_said_and_the_zone_is_as_it_was(monkeypatch):
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setenv("TZ", "Nowhere/Such_Place")
    assert timefmt.zone_note() == ("The time zone Nowhere/Such_Place is not read on this machine: it has no such "
                                   "zone. Times are shown in UTC.")      # P230's own words, never the Windows note
    assert not isinstance(timefmt.zone("America/New_York"), getattr(timefmt, "WindowsZone", ()))


@pytest.mark.skipif(sys.platform != "win32", reason="kernel32's own conversion: the Windows leg")
def test_G4_5_P185_on_windows_itself_kernel32_shows_each_time_at_its_own_dates_offset(monkeypatch):
    tz = timefmt.WindowsZone(timefmt._windows_source("Eastern Standard Time"))
    assert timefmt.whole("2026-07-04T16:00:00.000Z", tz) == "Sat Jul 4 2026 12:00 PM ET"
    assert timefmt.whole("2026-03-20T16:00:00.000Z", tz) == "Fri Mar 20 2026 12:00 PM ET"
    assert timefmt.whole("2026-12-04T01:00:00.000Z", tz) == "Thu Dec 3 2026 8:00 PM ET"
    assert timefmt.parse_deadline("2026-07-04 12:00", tz) == "2026-07-04T16:00:00.000Z"
    monkeypatch.delenv("TZ", raising=False)
    assert isinstance(timefmt.zone(), timefmt.WindowsZone)          # TZ not set: the machine's zone, by Windows
    # A zone asked for by its name, on a Windows Python with no zone database (the operator's laptop: 3.14, no
    # tzdata, read 2026-12-07): the machine's own zone, by Windows, never a fixed offset such as UTC+0.
    monkeypatch.setattr(timefmt, "_zoneinfo", lambda name: None)
    for asked in ("America/New_York", "America/Los_Angeles"):
        assert isinstance(timefmt.zone(asked), timefmt.WindowsZone), (asked, timefmt.zone(asked))
