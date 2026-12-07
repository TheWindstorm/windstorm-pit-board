"""P230 (G4.5): when TZ is set, the board shows TZ's zone, always.

Read in the code 2026-12-07 and run in a scratch process: TZ was read only when it held a zone name with a slash.
Set to a zone named without one (UTC, EST5EDT), to a POSIX rule (EST5EDT,M3.2.0,M11.1.0) or with a leading colon, it
was skipped and the /etc/localtime link chose the zone. With TZ='EST5EDT,M3.2.0,M11.1.0' and the link at Etc/UTC, as
on a stock cloud machine, a July 16:00 UTC time showed 4:00 PM UTC+0 where the machine's clock says 12:00 PM EDT
(FALSE).

The cure, as ruled: a TZ the zone database reads, with or without a slash, is that zone; any other TZ (a POSIX rule,
a leading colon) is the machine's clock, where libc applies TZ, each date at its own offset (P229's clock); an empty
TZ is UTC, as libc reads it. Only when TZ is not set does the /etc/localtime link decide. A display_tz or
PITBOARD_TZ the person set still comes first. On Windows TZ is read as P185 says, so this runs as Linux.

The /etc/localtime link is planted at Etc/UTC; where libc applies TZ, the machine's clock is planted as US Eastern."""
import sys
import time

import pytest

from pitboard import timefmt
from test_g4_5_p229_where_no_zone_can_be_read_each_time_is_at_its_own_dates_offset import eastern_clock

JULY, DECEMBER = "2026-07-04T16:00:00.000Z", "2026-12-04T16:00:00.000Z"
UTC = ("Sat Jul 4 2026 4:00 PM UTC+0", "Fri Dec 4 2026 4:00 PM UTC+0")
EASTERN = ("Sat Jul 4 2026 12:00 PM ET", "Fri Dec 4 2026 11:00 AM ET")
TOKYO = ("Sun Jul 5 2026 1:00 AM JST", "Sat Dec 5 2026 1:00 AM JST")
PARIS = ("Sat Jul 4 2026 6:00 PM CEST", "Fri Dec 4 2026 5:00 PM CET")

# TZ as set (None: not set), the display zone the person set (None: none), and what the board shows in July and
# in December.
CASES = [(None, None, UTC),                                    # TZ not set: the /etc/localtime link decides
         ("", None, UTC),                                      # set and empty: UTC, as libc reads it
         ("UTC", None, UTC),                                   # a zone named without a slash
         ("EST5EDT", None, EASTERN),
         ("Asia/Tokyo", None, TOKYO),                          # with a slash
         ("America/New_York", None, EASTERN),
         ("EST5EDT,M3.2.0,M11.1.0", None, EASTERN),            # a POSIX rule: the machine's clock, libc applies it
         (":America/New_York", None, EASTERN),                 # a leading colon: the same
         ("EST5EDT", "Europe/Paris", PARIS)]                   # a zone the person set comes first


@pytest.fixture
def stock_linux(monkeypatch, tmp_path):
    """A Linux machine whose /etc/localtime is a link to Etc/UTC, as a stock cloud machine has it."""
    from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
    try:
        for name in ("Etc/UTC", "EST5EDT", "Asia/Tokyo", "America/New_York", "Europe/Paris"):
            ZoneInfo(name)
    except ZoneInfoNotFoundError:
        pytest.skip("this system has no zone database (on Windows, P185's tests are its own)")
    target = tmp_path / "usr" / "share" / "zoneinfo" / "Etc" / "UTC"
    target.parent.mkdir(parents=True)
    target.write_bytes(b"")
    link = tmp_path / "localtime"
    try:
        link.symlink_to(target)
    except OSError as e:
        pytest.skip(f"this system makes no link here ({e})")
    monkeypatch.setattr(timefmt, "LOCALTIME", str(link))
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(time, "localtime", eastern_clock)      # libc's reading of the TZ in the case


@pytest.mark.parametrize("tz,display,want", CASES, ids=[f"TZ={c[0]!r}" + (f",display={c[1]}" if c[1] else "")
                                                         for c in CASES])
def test_G4_5_P230_when_tz_is_set_the_board_shows_its_zone(stock_linux, monkeypatch, tz, display, want):
    if tz is None:
        monkeypatch.delenv("TZ", raising=False)
    else:
        monkeypatch.setenv("TZ", tz)
    zone = timefmt.zone(display)
    got = (timefmt.whole(JULY, zone), timefmt.whole(DECEMBER, zone))
    assert got == want, f"TZ={tz!r}, display zone {display!r}: {zone!r} shows {got}, not {want}"


# A TZ naming a zone this machine does not have, as a set of zone names the zone database cannot read (None: none
# at all, a small container with no tzdata), and the name the note says.
UNREAD = [("Japan", {"Japan"}, "Japan"),                       # an old alias that newer systems do not install
          (":Japan", {"Japan"}, "Japan"),                      # a colon name whose file is missing
          ("America/New_York", None, "America/New_York")]      # a small container with no tzdata


@pytest.mark.parametrize("tz,missing,said", UNREAD, ids=[f"TZ={u[0]!r}" for u in UNREAD])
def test_G4_5_P230_a_tz_naming_a_zone_this_machine_does_not_have_is_utc_and_said(stock_linux, monkeypatch, tmp_path,
                                                                                tz, missing, said):
    import io
    from conftest import NO_CLAUDE_PATH
    from pitboard import cli
    real = timefmt._zoneinfo
    monkeypatch.setattr(timefmt, "_zoneinfo", lambda name: None if missing is None or name in missing else real(name))
    monkeypatch.setenv("TZ", tz)
    zone = timefmt.zone()
    got = (timefmt.whole(JULY, zone), timefmt.whole(DECEMBER, zone))
    assert got == UTC, f"TZ={tz!r}: {zone!r} shows {got}, not UTC labelled UTC+0"
    note = f"The time zone {said} is not read on this machine: it has no such zone. Times are shown in UTC."
    assert timefmt.zone_note() == note
    home = tmp_path / "home"
    (home / ".claude").mkdir(parents=True)
    for k, v in (("HOME", str(home)), ("USERPROFILE", str(home)), ("PATH", NO_CLAUDE_PATH),
                 ("PITBOARD_MACHINE", "studio-1"), ("PITBOARD_LANE", "studio")):
        monkeypatch.setenv(k, v)
    for k in ("PITBOARD_HOME", "PITBOARD_TZ", "CLAUDE_CODE_SESSION_ID", "NO_COLOR", "CLAUDE_CONFIG_DIR", "COLUMNS"):
        monkeypatch.delenv(k, raising=False)
    out, err = io.StringIO(), io.StringIO()
    cli.main(["board", "--plain"], stdout=out, stderr=err)
    shown = out.getvalue() + err.getvalue()
    assert " ".join(shown.split()).count(note) == 1, shown          # said once, on the board
    for read in ("EST5EDT,M3.2.0,M11.1.0", "UTC", ""):             # a TZ that is read: nothing is said
        monkeypatch.setenv("TZ", read)
        assert timefmt.zone_note() is None, read
