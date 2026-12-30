"""Pit Board time (plan G4): UTC inside, the display time zone outside (INV4).

Stored times are UTC strings made by contract.ts_of. This module turns them
into what a person reads, and turns a person's deadline into a stored time.
Standard library only.
"""
import os
import re
import sys
import time
from datetime import datetime, timedelta, timezone, tzinfo

from . import contract

US_LABELS = {"EST": "ET", "EDT": "ET", "CST": "CT", "CDT": "CT",
             "MST": "MT", "MDT": "MT", "PST": "PT", "PDT": "PT"}


class DeadlineError(ValueError):
    """A deadline the operator or agent typed that G4.4 does not accept."""


LOCALTIME = "/etc/localtime"


def _system_zone_name():
    """The system zone's IANA name: TZ, else the /etc/localtime link (Linux, macOS), else None."""
    tz = os.environ.get("TZ", "").lstrip(":")
    if tz and "/" in tz and not tz.startswith("/"):
        return tz
    try:
        target = os.path.realpath(LOCALTIME)
    except OSError:
        return None
    marker = "zoneinfo/"
    i = target.find(marker)
    return target[i + len(marker):] if i >= 0 and target != LOCALTIME else None


def _zoneinfo(name):
    try:
        from zoneinfo import ZoneInfo
        return ZoneInfo(name)
    except Exception:
        return None


# P185: Windows' names for the four US zones, and the abbreviations US_LABELS turns into ET, CT, MT, PT.
WINDOWS_US = {"Eastern Standard Time": ("EST", "EDT"), "Central Standard Time": ("CST", "CDT"),
              "Mountain Standard Time": ("MST", "MDT"), "Pacific Standard Time": ("PST", "PDT")}


class WindowsZone(tzinfo):
    """P185: a zone as Windows itself converts it, at the offset that held on each date. Windows' Python has no
    zone database, so a fixed offset was all there was: today's, wrong by an hour across a daylight saving change.
    `source` converts a naive UTC time to the zone's wall time (to_local) and back (to_utc); it carries the zone's
    Windows name (key) and its standard offset (std)."""

    def __init__(self, source):
        self.source = source

    def fromutc(self, dt):
        utc = dt.replace(tzinfo=None)
        wall = self.source.to_local(utc)
        later = self.source.to_utc(wall) != utc       # the second time this wall time is shown (a repeated hour)
        return wall.replace(tzinfo=self, fold=1 if later else 0)

    def utcoffset(self, dt):
        if dt is None:
            return self.source.std
        wall = dt.replace(tzinfo=None, fold=0)
        utc = self.source.to_utc(wall)
        if dt.fold:                       # the second of a repeated hour: the later UTC time that shows this wall time
            for mins in (60, 30, 120):
                later = utc + timedelta(minutes=mins)
                if self.source.to_local(later) == wall:
                    return wall - later
        return wall - utc

    def dst(self, dt):
        return None

    def tzname(self, dt):
        names = WINDOWS_US.get(self.source.key)
        if not names:
            return None                   # label() then says the offset, UTC+1
        return names[0] if self.utcoffset(dt) == self.source.std else names[1]

    def __repr__(self):
        return f"WindowsZone({self.source.key!r})"


class _Kernel32Source:
    """Windows' own conversion (kernel32), for the machine's zone or, given its key, a named Windows zone."""

    def __init__(self, ctypes, info, system_time):
        self._ctypes, self._info, self._st = ctypes, info, system_time
        self._k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        self.key = info.TimeZoneKeyName
        self.std = timedelta(minutes=-(info.Bias + info.StandardBias))

    def _call(self, fn, wall):
        c = self._ctypes
        given = self._st(wall.year, wall.month, 0, wall.day, wall.hour, wall.minute, wall.second, 0)
        out = self._st()
        if not fn(c.byref(self._info), c.byref(given), c.byref(out)):
            raise OSError(c.get_last_error(), f"Windows could not convert {wall} in the zone {self.key}")
        return datetime(out.wYear, out.wMonth, out.wDay, out.wHour, out.wMinute, out.wSecond, wall.microsecond)

    def to_local(self, utc):
        return self._call(self._k32.SystemTimeToTzSpecificLocalTimeEx, utc)

    def to_utc(self, wall):
        return self._call(self._k32.TzSpecificLocalTimeToSystemTimeEx, wall)


def _windows_source(key=None):
    """P185: kernel32's conversion for the machine's zone (key None) or the Windows zone named key; None where
    it cannot be had (not Windows)."""
    try:
        import ctypes
        from ctypes import wintypes

        class SYSTEMTIME(ctypes.Structure):
            _fields_ = [(n, wintypes.WORD) for n in ("wYear", "wMonth", "wDayOfWeek", "wDay", "wHour", "wMinute",
                                                     "wSecond", "wMilliseconds")]

        class DTZI(ctypes.Structure):     # DYNAMIC_TIME_ZONE_INFORMATION
            _fields_ = [("Bias", wintypes.LONG), ("StandardName", wintypes.WCHAR * 32), ("StandardDate", SYSTEMTIME),
                        ("StandardBias", wintypes.LONG), ("DaylightName", wintypes.WCHAR * 32),
                        ("DaylightDate", SYSTEMTIME), ("DaylightBias", wintypes.LONG),
                        ("TimeZoneKeyName", wintypes.WCHAR * 128), ("DynamicDaylightTimeDisabled", wintypes.BOOLEAN)]

        info = DTZI()
        if key is None:
            get = ctypes.WinDLL("kernel32").GetDynamicTimeZoneInformation
            get.restype = wintypes.DWORD
            if get(ctypes.byref(info)) == 0xFFFFFFFF:
                return None
        else:
            enum = ctypes.WinDLL("advapi32").EnumDynamicTimeZoneInformation
            enum.restype = wintypes.DWORD
            i = 0
            while True:
                if enum(wintypes.DWORD(i), ctypes.byref(info)) != 0:
                    return None
                if info.TimeZoneKeyName == key:
                    break
                i += 1
        return _Kernel32Source(ctypes, info, SYSTEMTIME)
    except (ImportError, OSError, AttributeError):
        return None


EPOCH = datetime(1970, 1, 1)


class LocalClock(tzinfo):
    """P229 (G4.5): the zone where neither a zone database nor Windows' own zone can be had. Each moment is shown at
    its own date's offset as the machine's clock reads it (time.localtime of that moment), never one offset read at
    start for every date. On Windows it carries no name, so the label is UTC±N, never Windows' long zone name;
    elsewhere it is that moment's own zone abbreviation. A moment the clock refuses (a negative or far time) is
    shown in UTC, labelled UTC+0, which is true."""

    def __init__(self, localtime=None):
        self._localtime = localtime or time.localtime

    def _at(self, utc):
        """(offset, name) of the naive UTC time utc on the machine's clock; UTC with no name where it refuses."""
        try:
            t = self._localtime((utc - EPOCH) // timedelta(seconds=1))
            off = timedelta(seconds=t.tm_gmtoff)
        except (OSError, OverflowError, ValueError, TypeError):
            return timedelta(0), None
        return off, (None if sys.platform == "win32" else (t.tm_zone or None))

    def fromutc(self, dt):
        utc = dt.replace(tzinfo=None)
        wall = (utc + self._at(utc)[0]).replace(tzinfo=self)
        return wall.replace(fold=1) if self._utc(wall) != utc else wall   # the second time a wall time is shown

    def _utc(self, dt):
        """The UTC time the wall time dt shows: of two (a repeated hour) the first, or with fold=1 the second; in a
        skipped hour, as read at the offset before it."""
        wall = dt.replace(tzinfo=None, fold=0)
        offs = {self._at(wall + timedelta(hours=h))[0] for h in (-24, 0, 24)}
        found = sorted(wall - o for o in offs if self._at(wall - o)[0] == o)
        if not found:
            return wall - self._at(wall - timedelta(hours=24))[0]
        return found[-1] if dt.fold and len(found) > 1 else found[0]

    def utcoffset(self, dt):
        if dt is None:
            return self._at(datetime.now(timezone.utc).replace(tzinfo=None))[0]
        return dt.replace(tzinfo=None) - self._utc(dt)

    def dst(self, dt):
        return None

    def tzname(self, dt):
        return self._at(self._utc(dt))[1] if dt is not None else None

    def __repr__(self):
        return "LocalClock()"


UTC_NAMES = {"UTC", "UCT", "GMT", "Universal", "Zulu", "Etc/UTC", "Etc/UCT", "Etc/GMT", "Etc/Universal", "Etc/Zulu"}

# P255: the POSIX rules with daylight saving time that are a US zone's own, and Windows' name of that zone.
WINDOWS_RULES = {"".join((std, hours, dst)): key for (key, (std, dst)), hours in zip(WINDOWS_US.items(), "5678")}


def _windows_rule(name):
    """P255: on Windows, the zone of a name that needs no zone list: UTC by one of its names; a US zone's POSIX rule
    (EST5EDT), converted by Windows itself at each date's offset; a rule that is one offset for every date (EST5,
    <+0530>-5:30; POSIX counts west of Greenwich as plus), shown by that offset. None for any other name."""
    if name in UTC_NAMES:
        return timezone.utc
    if name in WINDOWS_RULES:
        source = _windows_source(WINDOWS_RULES[name])
        return WindowsZone(source) if source is not None else None
    m = re.fullmatch(r"(?:[A-Za-z]{3,}|<[A-Za-z0-9+-]{3,}>)([+-]?)([0-9]{1,2})(?::([0-5][0-9]))?", name, re.ASCII)
    if not m or int(m[2]) > 14:
        return None
    off = timedelta(hours=int(m[2]), minutes=int(m[3] or 0))
    return timezone(off if m[1] == "-" else -off)


def _named(name):
    """The zone this name reads as here, or None: from the zone list, else on Windows by the name alone (P255)."""
    z = _zoneinfo(name)
    return _windows_rule(name) if z is None and sys.platform == "win32" else z


def _tz_zone(tz):
    """P230: (the zone TZ names, the name this machine has no zone for or None), off Windows. Empty is UTC, as libc
    reads it; a zone the zone database reads is that zone; a POSIX rule (it carries an offset, so a digit) or a
    path to a file that is there, with or without a colon, is the machine's clock, where libc applies TZ. A bare
    name, a colon name or a path whose file is missing names a zone this machine does not have: UTC, which libc
    shows under that name."""
    name = tz[1:] if tz.startswith(":") else tz
    if not name.strip() or name in UTC_NAMES:  # empty, or UTC by one of its names: UTC with no zone data at all
        return timezone.utc, None
    if not name.startswith("/"):
        z = _zoneinfo(name)
        if z is not None:
            return z, None
    if name.startswith("/"):                   # a file, with or without a colon, as glibc reads it
        return (LocalClock(), None) if os.path.isfile(name) else (timezone.utc, name)
    if tz.startswith(":"):
        return timezone.utc, name
    if any(ch.isdigit() for ch in name):
        return LocalClock(), None
    return timezone.utc, name

def zone_note(name=None):
    """P185: on Windows with no zone database, a zone asked for by its name (TZ, PITBOARD_TZ, display_tz) is not
    read, and times are shown in Windows' own zone. P230: elsewhere, a TZ naming a zone this machine does not have
    is shown as UTC, and that is said. Said once, where the board names its home; None where nothing is unread."""
    if name and _named(name) is None and (sys.platform != "win32" or _zoneinfo("America/New_York") is not None):
        return (f"The time zone {name} is not read on this machine: it has no such zone. "   # P380: the setting's
                f"Times are shown in {label(datetime.now(timezone.utc).astimezone(zone(name)))}.")
    if sys.platform != "win32":
        tz = os.environ.get("TZ")
        if tz is None or (name and _zoneinfo(name) is not None):
            return None
        missing = _tz_zone(tz)[1]
        return (f"The time zone {missing} is not read on this machine: it has no such zone. Times are shown in UTC."
                if missing else None)
    asked = name or os.environ.get("TZ", "").lstrip(":")
    if not asked or _named(asked) is not None:
        return None
    return (f"The time zone {asked} is not read on this Windows: its Python has no time zone list. "
            "Times are shown in Windows' own time zone.")


def unread_zone(name=None):
    """P380: the zone asked for (the setting's name, else TZ) that names no zone read here; None when it is read."""
    if name:
        return None if _named(name) is not None else name
    tz = os.environ.get("TZ")
    if tz is None:
        return None
    if sys.platform != "win32":
        return _tz_zone(tz)[1]
    tz = tz.lstrip(":")
    return tz if tz and _named(tz) is None else None


def zone(name=None):
    """G4.5: the display zone. None = the system zone, by its IANA name when it can be found
    (so the label is ET, not UTC-5); on Windows, Windows' own zone at each date's offset (P185);
    else the machine's own clock, each date at its own offset (P229). When TZ is set, TZ decides, always (P230):
    a zone the zone database reads, with or without a slash, is that zone; a POSIX rule or a path to a file that is
    there is the machine's clock, where libc applies TZ. Only when TZ is not set does /etc/localtime decide. On
    Windows a name that needs no zone list is read by itself, whichever setting gives it (P255)."""
    z = _named(name) if name else None
    if z is not None:
        return z
    tz = os.environ.get("TZ")
    if tz is not None and sys.platform != "win32":
        return _tz_zone(tz)[0]
    if tz and sys.platform == "win32":
        z = _named(tz.lstrip(":"))
    if z is None:
        sysname = _system_zone_name()
        z = _zoneinfo(sysname) if sysname else None
    if z is not None:
        return z
    if sys.platform == "win32":
        source = _windows_source()
        if source is not None:
            return WindowsZone(source)
    return LocalClock()


def label(dt):
    """G4.2: the zone label, e.g. ET; a fixed offset shows as UTC-5."""
    name = dt.tzname() or ""
    if name in US_LABELS:
        return US_LABELS[name]
    if name.startswith("UTC") or not name or name[0] in "+-":
        off = dt.utcoffset() or timedelta(0)
        mins = int(off.total_seconds() // 60)
        sign = "+" if mins >= 0 else "-"
        h, m = divmod(abs(mins), 60)
        return f"UTC{sign}{h}" + (f":{m:02d}" if m else "")
    return name


def _clock(dt):
    return dt.strftime("%I:%M %p").lstrip("0")


def show(stored, tz, now=None):
    """G4.2: '7:04 PM ET' today, 'Tue 7:04 PM ET' within 6 days, 'Nov 3 7:04 PM ET' otherwise."""
    dt = contract.parse_ts(stored).astimezone(tz)
    now = (now or datetime.now(timezone.utc)).astimezone(tz)
    lab = label(dt)
    days = abs((dt.date() - now.date()).days)
    if days == 0:
        return f"{_clock(dt)} {lab}"
    if days <= 6:
        return f"{dt.strftime('%a')} {_clock(dt)} {lab}"
    return f"{dt.strftime('%b')} {dt.day} {_clock(dt)} {lab}"


def whole(stored, tz):
    """P88: a time with its day and its year, for a view that may be read long after it was written:
    'Wed Nov 25 2026 7:04 PM ET'."""
    dt = contract.parse_ts(stored).astimezone(tz)
    return f"{dt.strftime('%a %b')} {dt.day} {dt.year} {_clock(dt)} {label(dt)}"


MONTHS = ("JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC")   # never the locale's


def asked(stored, tz):
    """P155: when an ask was asked, as every list shows it: the day in two digits, the month in three capital letters
    and the year in two digits with no spaces, then the time in the display zone with its label: '01DEC26 7:04 PM ET'.
    A list's header gives its own time in the same form."""
    dt = contract.parse_ts(stored).astimezone(tz)
    return f"{dt.day:02d}{MONTHS[dt.month - 1]}{dt.year % 100:02d} {_clock(dt)} {label(dt)}"


def waited(stored, until=None):
    """P155: how long an ask has waited, as every list shows it, in two units read at a glance: '6 days 4 h' from a
    day on, '5 h 12 min' under a day, '12 min' under an hour ('under 1 min' under a minute). `until`: the moment it
    stopped waiting (a closed ask), else now. Never negative."""
    until = until or datetime.now(timezone.utc)
    mins = int(max(0, (until - contract.parse_ts(stored)).total_seconds()) // 60)
    if mins < 1:
        return "under 1 min"
    if mins < 60:
        return f"{mins} min"
    if mins < 24 * 60:
        return f"{mins // 60} h {mins % 60} min"
    days = mins // (24 * 60)
    return f"{days} day{'s' if days != 1 else ''} {mins % (24 * 60) // 60} h"


def age(stored, now=None):
    """G4.3, P94: a waiting time in plain units: "under 1 min", "1 min" to "59 min", "1 h" to "47 h", then
    "2 days" and up. Never negative, never a unit a person has to work out."""
    now = now or datetime.now(timezone.utc)
    secs = max(0, (now - contract.parse_ts(stored)).total_seconds())
    mins = int(secs // 60)
    if mins < 1:
        return "under 1 min"
    if mins < 60:
        return f"{mins} min"
    hours = mins // 60
    if hours < 48:
        return f"{hours} h"
    return f"{hours // 24} days"


_REL = re.compile(r"^\+(\d{1,5})([mhd])$")
_LOCAL_DT = re.compile(r"^(\d{4})-(\d{2})-(\d{2}) (\d{2}):(\d{2})$")
_LOCAL_D = re.compile(r"^(\d{4})-(\d{2})-(\d{2})$")


def _local(tz, y, mo, d, h, mi):
    # zoneinfo resolves a repeated hour (fall back) to its first occurrence (fold 0)
    return datetime(y, mo, d, h, mi).replace(tzinfo=tz)


def in_the_zone(text):
    """P380: is this deadline typed as a day, or a day and an hour, which are read in the display zone?"""
    return isinstance(text, str) and bool(_LOCAL_DT.match(text.strip()) or _LOCAL_D.match(text.strip()))


def parse_deadline(text, tz, now=None):
    """G4.4: ISO 8601 with offset or Z; 'YYYY-MM-DD HH:MM' or 'YYYY-MM-DD' (5:00 PM) in the
    display zone; or +Nm, +Nh, +Nd. Returns the stored UTC form; DeadlineError otherwise."""
    if not isinstance(text, str):
        raise DeadlineError(f"deadline not understood: {text!r}")
    t = text.strip()
    now = now or datetime.now(timezone.utc)
    try:
        m = _REL.match(t)
        if m:
            n, unit = int(m.group(1)), m.group(2)
            delta = {"m": timedelta(minutes=n), "h": timedelta(hours=n), "d": timedelta(days=n)}[unit]
            return contract.ts_of(now + delta)
        m = _LOCAL_DT.match(t)
        if m:
            y, mo, d, h, mi = (int(x) for x in m.groups())
            return contract.ts_of(_local(tz, y, mo, d, h, mi))
        m = _LOCAL_D.match(t)
        if m:
            y, mo, d = (int(x) for x in m.groups())
            return contract.ts_of(_local(tz, y, mo, d, 17, 0))
        if "T" in t and (t.endswith("Z") or re.search(r"[+-]\d{2}:\d{2}$", t)):
            dt = datetime.fromisoformat(t[:-1] + "+00:00" if t.endswith("Z") else t)
            if dt.tzinfo is not None:
                return contract.ts_of(dt)
    except (ValueError, OverflowError):
        pass
    raise DeadlineError(f"deadline not understood: {text}")
# P417: the last line of timefmt.py.
