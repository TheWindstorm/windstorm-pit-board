"""G4: time. Test names carry the codon IDs (plan rule 2)."""
from datetime import datetime, timedelta, timezone

import pytest

from conftest import NEEDS_ZONE_LIST, NO_ZONE_LIST, ZONE_LIST
from pitboard import contract as c
from pitboard import timefmt as t
from conftest import make_link

NY = t.zone("America/New_York")
NOW = datetime(2026, 11, 17, 19, 30, tzinfo=timezone.utc)  # Tue 2:30 PM ET


def test_G4_1_stored_form():
    assert c.TS.match(c.ts_of(NOW)) and c.ts_of(NOW) == "2026-11-17T19:30:00.000Z"


@pytest.mark.parametrize("stored,expect", [
    ("2026-11-18T00:04:00.000Z", "7:04 PM ET"),           # same ET day
    ("2026-11-15T13:00:00.000Z", "Sun 8:00 AM ET"),       # 2 days back
    ("2026-11-20T22:00:00.000Z", "Fri 5:00 PM ET"),       # 3 days ahead
    ("2026-11-03T13:00:00.000Z", "Nov 3 8:00 AM ET"),     # more than 6 days
    ("2026-07-04T16:00:00.000Z", "Jul 4 12:00 PM ET"),    # EDT also shows ET
])
@NEEDS_ZONE_LIST
def test_G4_2_shown_times(stored, expect):
    assert t.show(stored, NY, now=NOW) == expect


@pytest.mark.parametrize("zone_name,expect", [
    ("America/Chicago", "CT"), ("America/Denver", "MT"), ("America/Los_Angeles", "PT"),
    ("Europe/London", "GMT"),
])
@NEEDS_ZONE_LIST
def test_G4_2_zone_labels(zone_name, expect):
    dt = NOW.astimezone(t.zone(zone_name))
    assert t.label(dt) == expect


@pytest.mark.parametrize("ago,expect", [
    (timedelta(seconds=30), "under 1 min"), (timedelta(minutes=59), "59 min"), (timedelta(minutes=60), "1 h"),
    (timedelta(hours=47, minutes=59), "47 h"), (timedelta(hours=48), "2 days"), (timedelta(days=9), "9 days"),
    (timedelta(minutes=-5), "under 1 min"),                                  # P94: plain units
])
def test_G4_3_ages(ago, expect):
    assert t.age(c.ts_of(NOW - ago), now=NOW) == expect


NAMED = pytest.mark.skipif(not ZONE_LIST, reason=NO_ZONE_LIST)        # a case read in the named zone


@pytest.mark.parametrize("text,expect", [
    ("2026-11-20T17:00:00-05:00", "2026-11-20T22:00:00.000Z"),
    ("2026-11-20T22:00:00Z", "2026-11-20T22:00:00.000Z"),
    pytest.param("2026-11-20 17:00", "2026-11-20T22:00:00.000Z", marks=NAMED),
    pytest.param("2026-11-20", "2026-11-20T22:00:00.000Z", marks=NAMED),           # 5:00 PM that day
    pytest.param("2026-07-04", "2026-07-04T21:00:00.000Z", marks=NAMED),           # 5:00 PM EDT
    ("+30m", "2026-11-17T20:00:00.000Z"),
    ("+2h", "2026-11-17T21:30:00.000Z"),
    ("+3d", "2026-11-20T19:30:00.000Z"),
])
def test_G4_4_deadline_forms(text, expect):
    assert t.parse_deadline(text, NY, now=NOW) == expect


@pytest.mark.parametrize("text", ["tomorrow", "2026-11-20T17:00:00", "Thu 5pm", "+2w", "", "2026-13-01",
                                  "2026-11-20 25:00", None])
def test_G4_4_other_deadlines_refused(text):
    with pytest.raises(t.DeadlineError, match="deadline not understood"):
        t.parse_deadline(text, NY, now=NOW)


def test_G4_5_missing_zone_falls_back_to_local_offset():
    z = t.zone("No/Such_Zone")
    dt = NOW.astimezone(z)
    assert dt.utcoffset() is not None
    lab = t.label(datetime(2026, 1, 1, tzinfo=timezone(timedelta(hours=-5))))
    assert lab == "UTC-5"


@NEEDS_ZONE_LIST
def test_G4_5_system_zone_by_name_from_TZ(monkeypatch):
    monkeypatch.setenv("TZ", "America/Chicago")
    assert t.label(NOW.astimezone(t.zone())) == "CT"
    monkeypatch.setenv("TZ", ":America/Los_Angeles")
    assert t.label(NOW.astimezone(t.zone(None))) == "PT"


def test_G4_5_system_zone_by_name_from_localtime_link(monkeypatch, tmp_path):
    monkeypatch.delenv("TZ", raising=False)
    fake = tmp_path / "usr" / "share" / "zoneinfo" / "America" / "New_York"
    fake.parent.mkdir(parents=True)
    fake.write_bytes(b"")
    link = tmp_path / "localtime"
    make_link(fake, link)
    monkeypatch.setattr(t, "LOCALTIME", str(link))
    assert t.label(NOW.astimezone(t.zone())) == "ET"
    monkeypatch.setattr(t, "LOCALTIME", str(tmp_path / "missing"))
    assert t.zone().utcoffset(None) is not None       # fixed offset, still works


@NEEDS_ZONE_LIST
def test_G4_5_bad_name_uses_the_system_zone(monkeypatch):
    monkeypatch.setenv("TZ", "America/Denver")
    assert t.label(NOW.astimezone(t.zone("No/Such_Zone"))) == "MT"
