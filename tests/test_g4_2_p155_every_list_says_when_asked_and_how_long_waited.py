"""G4.2, P155: in every list of asks, each item shows the date and time it was asked and how long it has waited, and
the list's header gives its own time in the same form. The date is the day in two digits, the month in three capital
letters and the year in two digits, with no spaces (01DEC26), then the time in the display zone with its label. The
wait is days and hours ("6 days 4 h"), under a day hours and minutes ("5 h 12 min"), under an hour minutes
("12 min"). Where a line has no room, the title is cut, not the date or the wait.

Seen 2026-12-01 by the person Pit Board is for, on their own machine: a list's header gave a time and no date, and an
item said only how long ago in one unit ("6d"), so which day an ask was made could not be read.

The zones are fixed offsets carrying their own names, so the test reads the same on a system with no zone database.
The moment is one where the day in New York is not the day in Tokyo, nor in UTC."""
import re
from datetime import datetime, timedelta, timezone

import pytest

from pitboard import contract as c, page, render as R, store, timefmt

NOW = datetime(2026, 11, 17, 4, 10, tzinfo=timezone.utc)      # 11:10 PM ET on the 16th, 1:10 PM JST on the 17th
ET = timezone(timedelta(hours=-5), "EST")                      # shown as ET
JST = timezone(timedelta(hours=9), "JST")


def ask(n, ago, title):
    return {"uid": f"{n:032x}", "ask": f"A{n}", "status": "open", "kind": "question", "severity": "blocking",
            "title": title, "suggested": "", "steps": [], "deadline": None, "asked_at": c.ts_of(NOW - ago),
            "answer": None, "answered_via": None, "answered_at": None, "done_at": None, "withdrawn_at": None,
            "withdrawn_reason": None, "machine": "studio-1", "lane": "api", "lane_name": "API Server"}


ASKS = [ask(1, timedelta(minutes=12), "Under an hour?"),
        ask(2, timedelta(hours=5, minutes=12), "Under a day?"),
        ask(3, timedelta(days=6, hours=4), "Several days, with a title long enough to be cut at a narrow width?")]
WAIT = {"A1": "12 min", "A2": "5 h 12 min", "A3": "6 days 4 h"}
WHEN = {ET: {"now": "16NOV26 11:10 PM ET", "A1": "16NOV26 10:58 PM ET", "A2": "16NOV26 5:58 PM ET",
             "A3": "10NOV26 7:10 PM ET"},
        JST: {"now": "17NOV26 1:10 PM JST", "A1": "17NOV26 12:58 PM JST", "A2": "17NOV26 7:58 AM JST",
              "A3": "11NOV26 9:10 AM JST"}}


def lists(tz, width=200):
    """Every list of asks at one moment: {name: (its header line or None, its text)}. The board is what a typed `pb`
    shows, the history what `pb all` shows, the reminder what the session-start hook prints."""
    board = R.board_open(ASKS, "API Server", tz, NOW, width=width, plain=True)
    history = R.board_history(ASKS, "API Server", tz, NOW, width=width, plain=True)
    return {"the board (pb)": (board.splitlines()[0], board),
            "the history (pb all)": (history.splitlines()[0], history),
            "the reminder": (None, R.reminder_text("api", "API Server", "studio-1", ASKS, tz, NOW)),
            "pitboard list": (None, R.list_lines(ASKS, tz, NOW, width=width, plain=True)),
            "pitboard list --all-lanes": (None, R.every_lane(ASKS, {"api": "API Server"}, tz, NOW, width=width,
                                                             plain=True)[1])}


BETWEEN = r",?\s+(?:waiting\s+)?"      # a list's columns, or the reminder's "asked <when>, waiting <wait>"


def line_of(text, ref):
    return next((ln for ln in text.splitlines() if re.match(rf"(?:API Server\s+|- )?{ref}\b", ln)), "")


@pytest.mark.parametrize("tz", [ET, JST], ids=["new-york", "tokyo"])
def test_G4_2_P155_every_list_says_when_each_ask_was_asked_and_how_long_it_has_waited(tz):
    faults = []
    for name, (header, text) in lists(tz).items():
        if header is not None and not header.endswith(" · " + WHEN[tz]["now"]):
            faults.append(f"{name}: the header does not end with its time in the date's form: {header!r}")
        for a in ASKS:
            ln, when, wait = line_of(text, a["ask"]), WHEN[tz][a["ask"]], WAIT[a["ask"]]
            if not re.search(re.escape(when) + BETWEEN + re.escape(wait), ln) or ln.find(a["title"]) < ln.find(wait):
                faults.append(f"{name}: the line of {a['ask']} is not {when!r}, then {wait!r}, then the title: {ln!r}")
    assert not faults, f"{len(faults)} faults\n" + "\n".join(faults)


def test_G4_2_P155_where_a_line_has_no_room_the_title_is_cut_not_the_date_or_the_wait():
    faults = []
    for width in (60, 70, 80, 100):
        for name, (_, text) in lists(ET, width).items():
            if name == "the reminder":                                 # read by the model, never cut
                continue
            ln, when = line_of(text, "A3"), WHEN[ET]["A3"]
            if when not in ln or WAIT["A3"] not in ln:
                faults.append(f"{name} at {width}: the date or the wait was cut: {ln!r}")
            if R.cols(ln) > width:
                faults.append(f"{name} at {width}: the line is wider than the width: {ln!r}")
            if ASKS[2]["title"] in ln:
                faults.append(f"{name} at {width}: the long title was not cut: {ln!r}")
    assert not faults, f"{len(faults)} faults\n" + "\n".join(faults)


HAND = dict(ask(4, timedelta(hours=2), "Plug the backup disk into the studio desk before tonight's nightly run starts"),
            kind="hand", steps=["Plug it in"])


def test_G4_2_P155_at_100_columns_each_ask_keeps_30_columns_of_its_own_words_or_is_whole():
    """100 columns is the default, so it is what a person sees, and the ask's own words are what they read (ruled by
    the skill's owner 2026-12-07). Counted after any fixed label (what it stops, YOUR HAND, PERMISSION): (a) an ask
    keeps 30 columns of its own words wherever the line can hold them; (b) where the way after the cut would leave
    fewer, the way stands on the line under it; (c) where even then the words would get fewer than 20 columns, they
    stand whole on their own indented line. At 100 that is the every-lane list's hand ask: the person's own act, in
    the list made to scan. A hand ask is among the cases: its line carries the longest label."""
    asks = ASKS + [HAND]
    shown = {"the board (pb)": R.board_open(asks, "API Server", ET, NOW, width=100, plain=True),
             "the history (pb all)": R.board_history(asks, "API Server", ET, NOW, width=100, plain=True),
             "pitboard list": R.list_lines(asks, ET, NOW, width=100, plain=True),
             "pitboard list --all-lanes": R.every_lane(asks, {"api": "API Server"}, ET, NOW, width=100, plain=True)[1]}
    faults = []
    for name, text in shown.items():
        lines = text.splitlines()
        for a in (ASKS[2], HAND):                                       # the two whose words do not fit whole
            ln = line_of(text, a["ask"])
            i = lines.index(ln)
            under = lines[i + 1] if i + 1 < len(lines) else ""
            alone = name == "pitboard list --all-lanes" and a is HAND
            if alone:                                                   # (c)
                if not ln.rstrip().endswith(("YOUR HAND:", "·")) or not under.startswith("    ") or \
                        a["title"] not in " ".join(x.strip() for x in lines[i + 1:i + 3]):
                    faults.append(f"{name}: the words of {a['ask']} are not whole on their own line: {lines[i:i + 3]!r}")
                continue
            at = ln.find(a["title"][:12])
            if at < 0:
                faults.append(f"{name}: none of the words of {a['ask']} is on its line: {ln!r}")
                continue
            own = ln[at:]
            if "… pitboard show " in own:                               # (a) the way after the cut
                own = own[:own.index("… pitboard show ") + 1]
                if R.cols(own) < 30:
                    faults.append(f"{name}: {a['ask']} keeps {R.cols(own)} columns of its own words: {ln!r}")
            elif not (own.endswith("…") and R.cols(ln) == 100 and re.fullmatch(rf"pitboard show {a['ask']}\b.*", under)):
                faults.append(f"{name}: {a['ask']} is cut and its way is not on the line under it: {lines[i:i + 2]!r}")
            elif R.cols(ln) - R.cols(ln[:at]) < 20:                     # (b) holds only where (c) does not
                faults.append(f"{name}: {a['ask']} keeps under 20 columns of its own words: {ln!r}")
    assert not faults, f"{len(faults)} faults\n" + "\n".join(faults)


def test_G4_2_P155_the_date_and_the_wait_in_their_one_form():
    faults = []
    for ago, want in ((timedelta(seconds=59), "under 1 min"), (timedelta(minutes=1), "1 min"),
                      (timedelta(minutes=59), "59 min"), (timedelta(hours=1), "1 h 0 min"),
                      (timedelta(hours=5, minutes=12), "5 h 12 min"), (timedelta(hours=23, minutes=59), "23 h 59 min"),
                      (timedelta(days=1), "1 day 0 h"), (timedelta(days=6, hours=4), "6 days 4 h"),
                      (timedelta(days=400, hours=23, minutes=59), "400 days 23 h"), (timedelta(minutes=-5), "under 1 min")):
        got = timefmt.waited(c.ts_of(NOW - ago), NOW)
        if got != want:
            faults.append(f"{ago} waited is shown as {got!r}, not {want!r}")
    for stored, tz, want in (("2026-12-01T14:04:00.000Z", ET, "01DEC26 9:04 AM ET"),
                             ("2026-01-01T04:59:00.000Z", ET, "31DEC25 11:59 PM ET"),      # the year changes too
                             ("2026-01-01T04:59:00.000Z", JST, "01JAN26 1:59 PM JST"),
                             ("2030-05-09T00:00:00.000Z", timezone.utc, "09MAY30 12:00 AM UTC+0")):
        got = timefmt.asked(stored, tz)
        if got != want:
            faults.append(f"{stored} in {tz} is shown as {got!r}, not {want!r}")
    assert not faults, f"{len(faults)} faults\n" + "\n".join(faults)


def test_G4_2_P155_the_page_gives_the_same_two_facts(monkeypatch):
    monkeypatch.setattr(page, "collect", lambda cfg: ({"api": "API Server"}, list(ASKS), [], {}))
    html = page.build(now=NOW, cfg=dict(store.DEFAULTS, machine="studio-1", display_tz="America/New_York"))
    for a in ASKS:
        section = html[html.index(f'<span class="id">{a["ask"]}</span>'):]
        section = section[:section.index("</section>")]
        assert f"waiting {WAIT[a['ask']]}" in section, section
        assert re.search(r"<dt>asked</dt><dd>\w{3} \w{3} \d{1,2} 20\d\d \d{1,2}:\d{2} [AP]M ", section), section
