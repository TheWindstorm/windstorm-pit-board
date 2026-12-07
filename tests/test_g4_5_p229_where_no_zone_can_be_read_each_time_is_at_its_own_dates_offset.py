"""P229 (G4.5): where neither a zone database nor Windows' own zone can be had, each time is shown at its own date's
offset as the machine's clock reads it.

Read in the code 2026-12-07, not seen on a machine: zone() fell back to ONE offset, read when it ran, for every date,
so in December a July time showed an hour wrong (FALSE). On Windows (kernel32 refuses, or Python has no ctypes) that
offset was named by Windows' long zone name, "Coordinated Universal Time", which pushed the board's lines past their
width; the project's CI showed that damage on Windows (run 47784214643, a mutant that took this road). The same
fallback serves Linux and macOS where the machine's zone has no name that can be read: named, not seen there.

The cure, as ruled: the machine's clock (time.localtime of each moment) gives each date its offset. On Windows the
label is UTC±N, never the long name; elsewhere it is that moment's own zone abbreviation. A moment the clock refuses
(a negative or far time) is shown in UTC, labelled UTC+0, which is true.

The machine's clock is planted: US Eastern, daylight time from 2026-03-08 07:00 UTC to 2026-11-01 06:00 UTC, standard
time otherwise, today in December, and it refuses a time before 1970 or past 2242, as Windows' does."""
import sys
import time
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from pitboard import contract as c, render as R, timefmt

SUMMER_START = datetime(2026, 3, 8, 7, tzinfo=timezone.utc).timestamp()
SUMMER_END = datetime(2026, 11, 1, 6, tzinfo=timezone.utc).timestamp()
NOW = datetime(2026, 12, 4, 16, tzinfo=timezone.utc)


def eastern_clock(seconds=None):
    """The machine's clock, as time.localtime: what it shows at a moment, its offset and its zone's abbreviation."""
    seconds = NOW.timestamp() if seconds is None else seconds
    if seconds < 0:
        raise OSError(22, "Invalid argument")
    if seconds > 2 ** 33:
        raise OverflowError("timestamp out of range for platform time_t")
    summer = SUMMER_START <= seconds < SUMMER_END
    return SimpleNamespace(tm_gmtoff=-4 * 3600 if summer else -5 * 3600, tm_zone="EDT" if summer else "EST",
                           tm_isdst=int(summer))


@pytest.fixture
def no_zone(monkeypatch):
    """No zone database, no name for the machine's zone, no Windows zone: only the machine's clock."""
    monkeypatch.setattr(timefmt, "_zoneinfo", lambda name: None)
    monkeypatch.setattr(timefmt, "_system_zone_name", lambda: None)
    monkeypatch.setattr(timefmt, "_windows_source", lambda key=None: None, raising=False)
    monkeypatch.setattr(time, "localtime", eastern_clock)
    monkeypatch.delenv("TZ", raising=False)

    def on(platform):
        monkeypatch.setattr(sys, "platform", platform)
        if platform == "win32":     # what Windows' Python reads where its zone is UTC, as on the project's CI
            monkeypatch.setattr(time, "tzname", ("Coordinated Universal Time", "Coordinated Universal Time"))
            monkeypatch.setattr(time, "timezone", 0)
            monkeypatch.setattr(time, "altzone", 0)
            monkeypatch.setattr(time, "daylight", 0)
        else:                       # what a Linux or macOS Python reads in US Eastern, in December
            monkeypatch.setattr(time, "tzname", ("EST", "EDT"))
            monkeypatch.setattr(time, "timezone", 5 * 3600)
            monkeypatch.setattr(time, "altzone", 4 * 3600)
            monkeypatch.setattr(time, "daylight", 1)
    return on


def ask(n, asked, title):
    return {"uid": f"{n:032x}", "ask": f"A{n}", "status": "open", "kind": "question", "severity": "blocking",
            "title": title, "suggested": "", "steps": [], "deadline": None, "asked_at": asked, "answer": None,
            "answered_via": None, "answered_at": None, "done_at": None, "withdrawn_at": None,
            "withdrawn_reason": None, "machine": "studio-1", "lane": "api", "lane_name": "API Server"}


ASKS = [ask(1, "2026-07-04T16:00:00.000Z", "Asked in summer, with a title long enough to be cut at the board's width?"),
        ask(2, "2026-12-04T15:00:00.000Z", "Asked in winter, with a title long enough to be cut at the board's width?")]


@pytest.mark.parametrize("platform,summer,winter", [("win32", "UTC-4", "UTC-5"), ("linux", "ET", "ET")],
                         ids=["windows", "linux-or-macos"])
def test_G4_5_P229_where_no_zone_can_be_read_each_time_is_shown_at_its_own_dates_offset(no_zone, platform, summer,
                                                                                         winter):
    no_zone(platform)
    faults = []
    for asked in (None, "America/New_York"):                       # the machine's zone, and a zone asked for by name
        tz = timefmt.zone(asked)
        for stored, want in (("2026-07-04T16:00:00.000Z", f"Sat Jul 4 2026 12:00 PM {summer}"),
                             ("2026-12-04T16:00:00.000Z", f"Fri Dec 4 2026 11:00 AM {winter}"),
                             ("1969-07-20T20:17:00.000Z", "Sun Jul 20 1969 8:17 PM UTC+0"),      # the clock refuses
                             ("2300-01-01T12:00:00.000Z", "Mon Jan 1 2300 12:00 PM UTC+0")):     # the clock refuses
            got = timefmt.whole(stored, tz)
            if got != want:
                faults.append(f"zone({asked!r}): {stored} is shown as {got!r}, not {want!r}")
        board = R.board_open(ASKS, "API Server", tz, NOW, width=100, plain=True)
        every = R.every_lane(ASKS, {"api": "API Server"}, tz, NOW, width=100, plain=True)[1]
        for name, text in (("the board", board), ("pitboard list --all-lanes", every)):
            for ln in text.splitlines():
                if R.cols(ln) > 100:
                    faults.append(f"zone({asked!r}), {name}: a line is wider than 100 columns: {ln!r}")
            for a, when in ((ASKS[0], f"04JUL26 12:00 PM {summer}"), (ASKS[1], f"04DEC26 10:00 AM {winter}")):
                if not any(ln.lstrip().startswith(("API Server", a["ask"])) and when in ln for ln in text.splitlines()):
                    faults.append(f"zone({asked!r}), {name}: {a['ask']} is not shown as asked {when!r}:\n{text}")
            if "Coordinated Universal Time" in text or "Standard Time" in text:
                faults.append(f"zone({asked!r}), {name}: a long zone name is shown:\n{text}")
    assert not faults, f"{len(faults)} faults\n" + "\n".join(faults)


def test_G4_5_P229_a_repeated_hour_keeps_its_two_moments_apart(no_zone):
    """2026-11-01 1:30 AM shows twice in US Eastern: first in daylight time, then an hour later in standard time.
    Each moment keeps its own offset, so going back to UTC gives each its own moment."""
    no_zone("win32")
    tz = timefmt.zone()
    for stored, label in (("2026-11-01T05:30:00.000Z", "UTC-4"), ("2026-11-01T06:30:00.000Z", "UTC-5")):
        moment = datetime.strptime(stored, "%Y-%m-%dT%H:%M:%S.000Z").replace(tzinfo=timezone.utc)
        shown = moment.astimezone(tz)
        assert (shown.hour, shown.minute, timefmt.label(shown)) == (1, 30, label), (stored, shown)
        assert shown.astimezone(timezone.utc) == moment, (stored, shown)
    assert c.ts_of(datetime(2026, 7, 4, 12, tzinfo=tz)) == "2026-07-04T16:00:00.000Z"
