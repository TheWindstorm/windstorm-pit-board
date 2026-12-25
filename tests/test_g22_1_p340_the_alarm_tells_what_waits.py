"""P340 (G22.1): what waits on the person is told to the person, with no agent running. Each of the row's clauses (a) to
(i), in a made home, with stand-ins for the desktop, the timer's programs and the address. tests/hold_file.py is the
writer every tool of the family carries, byte for byte."""
import ast
import json
import os
import pathlib
import re
import subprocess
import sys
import threading
import time

import pytest

import hold_file
from pitboard import alarm, cli, hooks, launch, leave, page, setup, store

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
H, D = 3600, 86400


NAME_OFF = getattr(alarm, "_name_off", None)


class Home(type(pathlib.Path())):
    """The made home's path, with what the stand-ins wrote down: .calls and .notices."""


@pytest.fixture
def home(tmp_path, monkeypatch):
    h = tmp_path / "h"
    h.mkdir()
    monkeypatch.setenv("HOME", str(h))
    monkeypatch.delenv("WINDSTORM_HOME", raising=False)
    monkeypatch.delenv("PITBOARD_HOME", raising=False)
    return h


@pytest.fixture
def own(home, monkeypatch):
    """The made home stands in for the account's own; no program of the system is started: each is written down."""
    home = Home(str(home))
    calls, notices, launchd = [], [], Launchd()

    def start(argv, timeout=20, **how):
        calls.append([str(a) for a in argv])
        if str(argv[0]).endswith("/launchctl"):            # on a Mac 0 means "it is there", whatever was asked before
            return launchd(argv, timeout)
        if argv[-1:] == ["--waits"] or "feed.py" in str(argv[-1]):
            r = subprocess.run(argv, stdin=subprocess.DEVNULL, capture_output=True, env=how.get("env"))
            return r.returncode, r.stdout.decode()
        if "Get-ExecutionPolicy" in str(argv[-1]):
            return 0, "RemoteSigned\r\n" + str(home / "Documents" / "profile.ps1")
        return 0, ""
    monkeypatch.setattr(alarm, "own_home", lambda: True)
    monkeypatch.setattr(alarm, "shell", lambda: "bash")
    monkeypatch.setattr(alarm, "start", start)
    monkeypatch.setattr(alarm, "_name_off", lambda: [], raising=False)    # never this computer's own registry
    monkeypatch.setattr(alarm, "desktops", lambda: [{}])
    monkeypatch.setattr(alarm, "desktop", lambda title, text: notices.append((title, text)) or ["handed to a stand-in"])
    home.calls, home.notices = calls, notices
    return home


def hold(ident="load", age=2 * D, now=None, skill="pit-stop", **how):
    """A hold file as its tool writes it, begun `age` seconds ago."""
    how = {"count": 1, "cause": "No session is updated", "step": "Close what loads the computer", "every_s": 600,
           "scope": "other", **how}
    hold_file.hold(skill, "9.9.9", ident, how.pop("count"), how.pop("cause"), how.pop("step"), how.pop("every_s"),
                   how.pop("scope"), **how)
    p = os.path.join(hold_file.folder(), f"{skill}.{ident}.json")
    return change(p, since=alarm._utc((now or time.time()) - age))


def change(p, **fields):
    with open(p, encoding="utf-8") as f:
        got = json.load(f)
    got.update(fields)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(got, f)
    return p


def ask(title="a title that names Maria", severity="urgent", hours_ago=30, deadline=None, lane="a-lane"):
    """An ask recorded by the command itself, its time set back in the lane's log."""
    out = subprocess.run([sys.executable, "-I", os.path.join(ROOT, "pitboard", "launch.py"), "add", "--title", title,
                          "--suggested", "yes", "--severity", severity, "--lane", lane] + (["--deadline", deadline] if deadline else []),
                         capture_output=True, text=True, encoding="utf-8", env=dict(os.environ))   # P295: conftest's mark
    assert out.returncode == 0, out.stderr
    p = store.log_path(lane)
    with open(p, encoding="utf-8") as f:
        rows = [json.loads(x) for x in f]
    rows[-1]["ts"] = alarm._utc(time.time() - hours_ago * H)[:-1] + ".000Z"
    with open(p, "w", encoding="utf-8") as f:
        f.writelines(json.dumps(r) + "\n" for r in rows)
    if os.path.exists(store.state_path(lane)):
        os.unlink(store.state_path(lane))


def joined(home, waits=()):
    """The alarm joined, with a feeder that says these waits: (id, age in seconds, deadline in seconds or None). Two
    seconds older than said: a time is written in whole seconds, and the caller's own clock was read before this one."""
    now = time.time()
    feed = home / "feed.py"
    feed.write_text("import json;print(json.dumps(" + repr({
        "waits": [{"id": i, "since": alarm._utc(now - a - 2), "deadline": d and alarm._utc(now + d)} for i, a, d in waits],
        "one": "ask waits on you", "many": "asks wait on you", "see": "the page", "unread": 0}) + "))")
    return alarm.join("pit-board", "9.9.9", [sys.executable, "-I", str(feed)])


def test_G22_1_P340_a_wait_is_told_from_its_first_day_to_its_end(own):
    """One wait's whole life, by the commands a person and an agent use; each clause has its own tests below."""
    now = time.time()
    ask("Sign the lease with Maria", severity="blocking", hours_ago=30.5, lane="closed-lane")
    assert "timer: " in "\n".join(cli.alarm_join())
    p = alarm.here("tools", "pit-board.json")                             # no installed version here: this checkout's
    argv = alarm.load(p)["asks"]
    change(p, asks=argv[:2] + [os.path.join(ROOT, "pitboard", "launch.py")] + argv[3:])
    words = alarm.run(now)
    assert len(words) == 1 and words[0].startswith("1 ask waits on you, for 30 hours. See: ")
    assert own.notices == [("Windstorm: 1 thing waits for you", words[0])]
    assert "Windstorm: 1 thing waits for you, the longest for 30 hours" in alarm.staying(now)[0]
    assert "it is in the notice again" in alarm.later("2h", now)
    assert alarm.run(now + 1200) == [] and len(alarm.run(now + 2 * H + 60)) == 1
    done = subprocess.run([sys.executable, "-I", os.path.join(ROOT, "pitboard", "launch.py"), "answer", "A1", "--by", "agent",
                           "--answer", "signed", "--lane", "closed-lane"], capture_output=True, text=True, encoding="utf-8",
                          env=dict(os.environ))                       # P295: conftest's mark
    assert done.returncode == 0, done.stderr
    assert alarm.run(now + 2 * D) == [] and alarm.staying(now + 2 * D)[0] is None
    leave.alarm_off(leave.Census(True), True, [store.home()])
    assert not os.path.exists(alarm.here())


# ---------------------------------------------------------------- (a)

def test_G22_1_P340_a_a_hold_speaks_at_24_hours_and_not_before(own):
    now = time.time()
    p = hold(age=23 * H, now=now)
    assert alarm.run(now) == [] and own.notices == []
    change(p, since=alarm._utc(now - 24 * H - 1))
    assert alarm.run(now) == ["1 waiting for 24 hours: No session is updated. Next: Close what loads the computer"]
    assert own.notices == [("Windstorm: 1 thing waits for you", alarm.lines(alarm.holds(now, alarm.remembered()[0])[0], now)[0])]


def test_G22_1_P340_a_an_ask_speaks_at_24_hours_or_with_its_deadline_under_24(own):
    now = time.time()
    joined(own, [("young", H, None), ("far", H, 25 * H)])
    assert alarm.run(now) == []
    joined(own, [("young", H, None), ("near", H, 23 * H), ("old", 25 * H, None)])
    assert alarm.run(now) == ["2 asks wait on you, the longest for 25 hours, 1 due within a day or past due. See: the page"]


def test_G22_1_P340_a_pit_board_gives_its_urgent_and_blocking_asks_of_every_lane(own):
    ask(severity="urgent", lane="one")
    ask(severity="blocking", lane="two", deadline="+5h")
    ask(severity="can-wait", lane="two")
    got = cli.alarm_waits()
    assert len(got["waits"]) == 2 and got["unread"] == 0
    assert all(alarm._epoch(w["since"]) for w in got["waits"])
    assert [bool(alarm._epoch(w["deadline"])) for w in got["waits"]].count(True) == 1


# ---------------------------------------------------------------- (b)

def test_G22_1_P340_b_three_channels_all_tried_each_result_written_down(own, monkeypatch):
    now = time.time()
    joined(own)
    hold(now=now)
    sent = []
    monkeypatch.setattr(alarm, "send", lambda title, text, has: sent.append((title, text)) or "the address answered 200")
    alarm.save(alarm.here("settings.json"), {"address": "https://example.org/x"})
    monkeypatch.setattr(alarm, "desktop", lambda *_: ["not shown (no bus)", "handed to the desktop"])
    told = alarm.run(now)
    assert sent == [("Windstorm: 1 thing waits for you", told[0])]
    with open(alarm.here("runs.log"), encoding="utf-8") as f:
        line = f.read()
    for word in ("desktop: not shown (no bus)", "desktop: handed to the desktop", "address: the address answered 200"):
        assert word in line and word in alarm.status(now)


def test_G22_1_P340_b_the_command_or_address_is_off_until_chosen(own, monkeypatch):
    assert alarm.send("t", "x", {}) is None
    with pytest.raises(alarm.Stop):
        alarm.choose(["--address", "http://example.org"])
    monkeypatch.setattr(alarm, "start", lambda argv, timeout=20, **how: (3, "no"))
    with pytest.raises(alarm.Stop, match="not kept"):                # one that fails when it is tried is not kept
        alarm.choose(["--command", sys.executable, "now"])
    assert not os.path.exists(alarm.here("settings.json"))
    monkeypatch.setattr(alarm, "start", lambda argv, timeout=20, **how: (0, ""))
    assert "Kept, and tried now" in alarm.choose(["--command", sys.executable, "now"])
    assert alarm.load(alarm.here("settings.json"))["command"][1:] == ["now"]
    alarm.choose(["--nothing"])
    assert alarm.load(alarm.here("settings.json")) == {}


def test_G22_1_P340_b_a_command_is_never_taken_from_the_current_folder(own, monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "teller").write_text("#!/bin/sh\n", encoding="utf-8")
    (tmp_path / "teller").chmod(0o755)
    monkeypatch.setenv("PATH", os.pathsep.join(["", ".", str(tmp_path / "none")]))
    with pytest.raises(alarm.Stop, match="no program on your PATH; give its full path"):
        alarm.choose(["--command", "teller"])
    asked = []
    monkeypatch.setattr(alarm, "WINDOWS", True)
    monkeypatch.setattr(os, "pathsep", ";")
    monkeypatch.setenv("PATH", ";.;tools;\\here;C:\\tools;\\\\host\\share")
    monkeypatch.setenv("PATHEXT", ".EXE;.CMD")
    monkeypatch.setattr(os.path, "isfile", lambda p: asked.append(p) or p.endswith("CMD") and "host" in p)
    assert alarm.on_path("teller") == os.path.join("\\\\host\\share", "teller.CMD")
    assert len(asked) == 4 and all(p.startswith(("C:\\tools", "\\\\host\\share")) for p in asked)
    assert alarm.on_path(".\\teller.cmd") is None and alarm.on_path("C:teller.cmd") is None and len(asked) == 4


def test_G22_1_P340_b_a_real_command_gets_the_words_on_its_input(home):
    out = home / "got.txt"
    code = f"import sys;open({str(out)!r},'wb').write(sys.stdin.buffer.read())"
    assert alarm.send("title", "one\ntwo", {"command": [sys.executable, "-c", code]}) == "the command ended with 0"
    assert out.read_bytes().split() == [b"title", b"one", b"two"]


def test_G22_1_P340_b_the_places_that_stay_say_it_until_the_wait_ends(own):
    now = time.time()
    joined(own)
    p = hold(now=now, detail=["session Blue"])
    alarm.run(now)
    said = "Windstorm: 1 thing waits for you, the longest for 2 days"
    assert alarm.staying(now + 60)[0] == said
    with open(alarm.here("line"), encoding="utf-8") as f:
        assert f.read().startswith(said)
    built = page.build()
    assert page.HOLDS in built and "No session is updated" in built and "session Blue" in built
    st = subprocess.run([sys.executable, "-I", os.path.join(ROOT, "pitboard", "launch.py"), "add", "--title", "x",
                         "--suggested", "yes", "--severity", "can-wait", "--lane", "here"], capture_output=True, text=True,
                        env=dict(os.environ))
    assert st.returncode == 0, st.stderr
    st = subprocess.run([sys.executable, "-I", os.path.join(ROOT, "pitboard", "launch.py"), "status", "--plain", "--lane",
                         "here"], capture_output=True, text=True, encoding="utf-8", input="{}")
    assert st.stdout.endswith(" · " + said), st.stdout
    out = hooks.session_start({"session_id": "s" * 8, "source": "startup", "session_title": "here"}, store.config())
    assert said in json.dumps(out, ensure_ascii=False)
    os.unlink(p)
    alarm.run(now + 1200)
    assert alarm.staying(now + 1260)[0] is None and not os.path.exists(alarm.here("line"))
    assert page.HOLDS not in page.build()


def test_G22_1_P340_b_setup_says_where_nobody_would_see_a_notice(own, monkeypatch):
    monkeypatch.setattr(alarm, "WINDOWS", False)
    monkeypatch.setattr(alarm, "MAC", False)
    monkeypatch.setattr(alarm, "desktops", lambda: [])
    monkeypatch.setattr(alarm, "login_file", lambda: (str(own / ".bashrc"), alarm.LOGIN))
    monkeypatch.setattr(alarm, "timer_files", lambda: [(alarm.here("t"), b"x")])
    assert any(x.startswith("No notice would reach you on this computer now: no desktop is open") for x in alarm.plan("x"))
    alarm.save(alarm.here("settings.json"), {"address": "https://example.org/x"})
    assert alarm.reach() is None


# ---------------------------------------------------------------- (c)

def test_G22_1_P340_c_one_notice_a_day_holds_every_wait_the_longest_first(own):
    now = time.time()
    joined(own, [("a", 3 * D, None)])
    hold("one", age=5 * D, now=now, cause="Cause one")
    hold("two", age=2 * D, now=now, cause="Cause two")
    told = alarm.run(now)
    assert [re.search(r"Cause \w+|asks? wait", x).group(0) for x in told] == ["Cause one", "ask wait", "Cause two"]
    assert [alarm.run(now + n * 1200) for n in range(1, 71)] == [[]] * 70            # 23 h 20 min
    assert alarm.run(now + D - 300) != []                                            # the timer's own play
    assert len(own.notices) == 2


def test_G22_1_P340_c_what_a_screen_has_no_room_for_is_said_with_its_number(own, monkeypatch):
    """Seen on macOS 13: an opened notice shows ten rows and cuts the rest with three dots, so the third wait lost its
    next step and nothing said that more waited."""
    rows = ["2 asks wait on you, the longest for 13 days. See: ~/.pitboard/views/asks.html",
            "3 waiting for 4 days: Copies do not sync here now. Next: Sign in again at the sync program's own window",
            "1 waiting for 3 days: A session is not updated: its account's limit screen is open. Next: Open that session "
            "and choose what to do at the limit screen",
            "60 waiting for 2 days: No session is updated: the computer is under heavy load. Next: Close what loads the "
            "computer, or wait: it looks again at 6 PM"]
    more = "And %d more: a new terminal says how to see all"
    alarm.save(alarm.here("login.json"), {"path": "x", "made": False})
    monkeypatch.setattr(alarm, "MAC", True)
    assert alarm.fit("\n".join(rows)).split("\n") == rows[:2] + [more % 2]
    assert alarm.fit("\n".join(rows[:2])).split("\n") == rows[:2]
    assert alarm.fit("\n".join(["one short wait"] * 12)).split("\n") == ["one short wait"] * 7 + [more % 5]
    long = "1 waiting for 2 days: " + "a cause of many words " * 30
    assert alarm.fit("\n".join([long, long])).split("\n") == [long, more % 1]
    monkeypatch.setattr(alarm, "MAC", False)
    assert alarm.fit("\n".join(rows)).split("\n") == rows
    assert alarm.fit("\n".join(rows * 2)).split("\n") == rows * 2
    assert alarm.fit("\n".join(rows * 3)).split("\n") == (rows * 2)[:7] + [more % 5]


def test_G22_1_P340_c_a_notice_no_desktop_took_is_given_at_the_next_sign_in(own, monkeypatch):
    """Signed out at the telling: the command is not run again, the desktop is tried at each run until one takes it."""
    now, sent, open_ = time.time(), [], []
    monkeypatch.setattr(alarm, "send", lambda title, text, has: sent.append(text) or "the command ended with 0")
    monkeypatch.setattr(alarm, "desktop", lambda title, text: ["handed to the desktop"] if open_ else ["no desktop is open"])
    p = hold(now=now)
    assert len(alarm.run(now)) == 1 and len(sent) == 1
    assert alarm.run(now + 1200) == [] and len(sent) == 1
    open_.append(1)                                                       # the person signs in
    assert len(alarm.run(now + 2400)) == 1 and len(sent) == 1
    assert alarm.run(now + 3600) == [] and alarm.run(now + 23 * H) == []  # and is told once, not at each run
    assert len(alarm.run(now + 2400 + D)) == 1 and len(sent) == 2
    open_.clear()
    alarm.run(now + 2 * D + 2400)
    os.unlink(p)                                                          # the wait ends before anyone signs in
    open_.append(1)
    assert alarm.run(now + 2 * D + 3600) == []


def test_G22_1_P340_c_later_is_quiet_for_a_day_then_the_wait_is_back(own):
    now = time.time()
    joined(own)
    hold(now=now)
    alarm.run(now)
    assert "it is in the notice again" in alarm.later(None, now + H)
    assert alarm.run(now + D) == [] and alarm.run(now + D + H - 60) == []
    assert alarm.staying(now + D + H)[0]                                 # it still shows in the places that stay
    assert alarm.run(now + D + H + 1) != []


def test_G22_1_P340_c_later_takes_a_time_and_is_never_the_end_of_a_wait(own):
    now = time.time()
    hold(now=now)
    alarm.run(now)
    alarm.later("3h", now)
    assert alarm.run(now + 2 * H) == [] and alarm.run(now + 3 * H + 1) != []
    for bad in ("soon", "2001-01-01 09:00"):
        with pytest.raises(alarm.Stop):
            alarm.later(bad, now)


def test_G22_1_P340_c_a_deadline_that_would_pass_before_the_next_notice_is_told_now_once(own):
    now = time.time()
    joined(own, [("a", 2 * D, None)])
    assert alarm.run(now)
    joined(own, [("a", 2 * D, None), ("b", 60, 5 * H)])
    assert len(alarm.run(now + 1200)) == 1
    assert alarm.run(now + 2400) == []


# ---------------------------------------------------------------- (d)

def test_G22_1_P340_d_a_dead_alarm_is_said_at_the_second_late_read(own):
    now = time.time()
    joined(own)
    alarm.run(now)
    assert alarm.staying(now + H - 60)[0] is None
    late = now + 5 * H                                                   # the computer may have slept: one late read
    assert alarm.staying(late)[0] is None
    assert alarm.staying(late + 24 * 60)[0] is None
    assert alarm.staying(late + 25 * 60)[0] == f"Windstorm's alarm has not run since {alarm.clock(int(now))}"
    alarm.run(late + H)
    assert alarm.staying(late + H + 60)[0] is None


def test_G22_1_P340_d_what_could_not_be_read_is_never_nothing_waiting(own):
    now = time.time()
    joined(own)
    p = hold(now=now)
    with open(p, "w") as f:
        f.write("{")
    alarm.run(now)
    assert alarm.staying(now + 1)[0] == "Windstorm: 1 could not be read"
    assert "Could not be read: pit-stop.load.json" in alarm.status(now)
    assert alarm.run(now + D + 1) != []                                  # a day of that is told too
    with open(alarm.here("ran.json"), "w") as f:
        f.write("[]")
    assert "could not be read" in alarm.staying(now + D + 2)[0]


def test_G22_1_P340_d_a_file_gone_between_the_list_and_the_read_is_a_hold_that_ended(own, monkeypatch):
    now = time.time()
    p, real = hold(now=now), alarm.load

    def load(path, none=None):
        if path == p and os.path.exists(p):
            os.unlink(p)
        return real(path, none)
    monkeypatch.setattr(alarm, "load", load)
    assert alarm.holds(now, alarm.remembered()[0]) == ([], [])


# ---------------------------------------------------------------- (e)

def test_G22_1_P340_e_an_old_stamp_says_the_program_has_not_run_since(own):
    now = time.time()
    joined(own)
    p = hold(now=now)
    change(p, stamped=alarm._utc(now - 7 * H))
    assert "has not run" not in alarm.run(now)[0]                        # late at one read: the computer may have slept
    alarm.run(now + 1200)
    said = alarm.status(now + 1200)
    assert f"The program that wrote this has not run since {alarm.clock(int(now - 7 * H))}" in said
    hold(now=now)                                                        # its writer ran again
    alarm.run(now + 2400)
    assert "has not run since" not in alarm.status(now + 2400)


def test_G22_1_P340_e_a_helper_that_died_with_nothing_to_say_is_told(own):
    now = time.time()
    hold_file.ran("mirror", "9.9.9", 600)
    p = os.path.join(hold_file.folder(), "mirror.ran.json")
    assert alarm.run(now) == []
    change(p, stamped=alarm._utc(now - 25 * H))
    alarm.run(now)
    assert alarm.run(now + 1200)[0].startswith("1 waiting for 25 hours: Mirror's own program has not run since ")


def test_G22_1_P340_e_a_hold_on_the_whole_computer_never_waits_without_its_end(own):
    now = time.time()
    joined(own)
    p = hold(now=now, scope="machine", ends=alarm._utc(now + H))
    change(p, ends=None)
    assert "names no end" in alarm.run(now)[0]
    change(p, ends=alarm._utc(now - H))
    assert "should have ended at" in alarm.status(now)


@pytest.mark.parametrize("fields", [{"stamped": "2999-01-01T00:00:00Z"}, {"since": "2999-01-01T00:00:00Z"}, {"since": "x"},
                                    {"kind": "else"}, {"every_s": "often"}, {"cause": ""}, {"form": 0}])
def test_G22_1_P340_e_a_file_that_breaks_the_contract_is_named_as_not_read(own, fields):
    now = time.time()
    change(hold(now=now), **fields)
    waits, unread = alarm.holds(now, alarm.remembered()[0])
    assert waits == [] and len(unread) == 1 and unread[0].startswith("pit-stop.load.json (")


def test_G22_1_P340_e_a_newer_form_still_speaks(own):
    now = time.time()
    change(hold(now=now), form=2, colour="blue")
    assert "written by a newer Windstorm" in alarm.run(now)[0]


# ---------------------------------------------------------------- (f), (g)

def test_G22_1_P340_f_g_only_a_setup_makes_the_timer_and_one_command_ends_it(own):
    out = hooks.session_start({"session_id": "s" * 8, "source": "startup", "session_title": "here"}, store.config())
    assert out and not os.path.exists(alarm.here()) and own.calls == []          # the install alone: nothing
    said = joined(own)
    assert any(x.startswith("timer: ") for x in said), said
    assert all(os.path.isfile(p) for p, _ in alarm.timer_files())
    path, line = alarm.login_file()
    with open(path, encoding="utf-8") as f:
        assert f.read().splitlines()[-1] == line
    assert alarm.main(["off"]) == 0
    assert not any(os.path.exists(p) for p, _ in alarm.timer_files()) and not os.path.exists(path)
    assert alarm.staying()[0] is None                                    # off is not dead
    assert joined(own) == [f"the alarm, version {alarm.VERSION}: off, as you left it"]
    assert alarm.main(["on"]) == 0 and all(os.path.isfile(p) for p, _ in alarm.timer_files())


def test_G22_1_P340_g_the_login_line_leaves_the_persons_file_byte_for_byte(own):
    path, _ = alarm.login_file()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    for was in (b"alias a=b\n", b"alias a=b", b"x\r\ny\r\n", "é\n".encode("latin-1")):
        with open(path, "wb") as f:
            f.write(was)
        joined(own)
        with open(path, "rb") as f:
            assert alarm.MARK.encode() in f.read()
        assert alarm.off() == []
        with open(path, "rb") as f:
            assert f.read().rstrip(b"\n") == was.rstrip(b"\n")
        os.unlink(alarm.here("off"))


def test_G22_1_P340_g_a_setup_by_the_command_a_person_types_makes_the_same_as_the_alarm_itself(home):
    """The launcher drops every name that is not on its list before Pit Board's code runs (P56). The alarm read four of
    those: by `pitboard setup` systemd was not reached, no shell was known, and the task had another name."""
    code = """import json, os, sys
sys.path.insert(0, sys.argv[1])
from pitboard import launch
if sys.argv[2] == "typed":
    launch.keep_named()
from pitboard import alarm
seen = []
alarm.start = lambda argv, timeout=20, **how: seen.append((how.get("env") or os.environ).get("XDG_RUNTIME_DIR")) or (0, "")
alarm.own_home, alarm.save = lambda: True, lambda *a: None
alarm.timer_on()
out = {"home": alarm.here(), "task": alarm.task_name(), "ran": sorted(set(map(str, seen)))}
if os.name != "nt":
    out["file"] = alarm.login_file()
print(json.dumps(out))"""
    env = dict(os.environ, WINDSTORM_HOME=str(home / "w"), USERPROFILE=str(home))
    if os.name != "nt" and sys.platform != "darwin":       # systemd's: launchctl is asked with no name of its own
        env.update(XDG_RUNTIME_DIR=f"/run/user/{os.getuid()}")
    said = {}
    for how in ("typed", "itself"):
        done = subprocess.run([sys.executable, "-c", code, ROOT, how], capture_output=True, text=True, env=env)
        assert done.returncode == 0, done.stderr
        said[how] = json.loads(done.stdout)
    assert said["typed"] == said["itself"] and str(home) in said["typed"]["home"], said


def test_G22_1_P340_g_every_name_the_alarm_reads_reaches_it_through_the_launcher():
    """The next name the alarm reads would be gone again on the road a person types: each is on the launcher's list, in
    whatever case it is written (Windows' own names have small letters), and a program that needs a name nobody here
    reads is started in one place, which gives it that name."""
    with open(os.path.join(ROOT, "pitboard", "alarm.py"), encoding="utf-8") as f:
        code = f.read()
    read = re.findall(r"""environ(?:\.get|\.pop|\.setdefault)?\s*[\[(]\s*["']([^"']+)["']""", code)
    read += re.findall(r"""["'](\w+)["']\s+(?:not\s+)?in\s+os\.environ""", code) + re.findall(r"""getenv\(["']([^"']+)["']""", code)
    assert "WINDSTORM_HOME" in read and "SystemRoot" in read
    assert sorted({n for n in read if n.upper() not in launch.NAMES}) == []
    every = len(re.findall(r"\bos\.environ\b", code))                    # a read written some other way is looked at here
    whole = len(re.findall(r"dict\(os\.environ|\*\*os\.environ", code))
    assert every == len(read) + whole, "a new way to read the environment: teach it to this test"
    assert code.count('"systemctl"') == 1 and 'XDG_RUNTIME_DIR=f"{RUN}/' in code


def test_G22_1_P340_g_a_start_file_the_alarm_made_goes_again_after_a_second_setup(own):
    """Seen on macOS 13: setup ran twice, and leaving took the line out but left the empty file it had made."""
    path, _ = alarm.login_file()
    assert not os.path.exists(path)
    for _ in range(3):
        assert alarm.login_on().startswith("one line in ")
    assert alarm.login_off() == [] and not os.path.exists(path)
    for text in (b"", b"mine\n"):                                        # a file the person has stays, however often setup runs
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(text)
        alarm.login_on(), alarm.login_on()
        assert alarm.login_off() == []
        with open(path, "rb") as f:
            assert f.read() == text


def test_G22_1_P340_g_a_made_home_gets_no_timer_and_no_notice(home, monkeypatch):
    monkeypatch.setattr(alarm, "start", lambda *a, **k: pytest.fail("a program of the system was started"))
    assert alarm.own_home() is False and setup.alarm_item() == []
    assert alarm.timer_on()[0] is False
    assert alarm.desktop("t", "x") == ["not shown (this is not the account's own home folder)"]


def test_G22_1_P340_g_setup_names_the_alarm_in_its_plan_before_it_makes_it(own):
    item, = setup.alarm_item()
    assert "a timer of your account" in item.action and " off" in item.action
    heard = setup.must_hear([item], store.home())
    assert any("makes a timer of your account" in x for x in heard)
    store.ensure_home()
    setup.apply([item], store.home())
    assert alarm.load(alarm.here("tools", "pit-board.json"))["asks"][-2:] == ["alarm", "--waits"]
    assert setup.alarm_item()[0].action == "keep (already on)"


# ---------------------------------------------------------------- (h)

def test_G22_1_P340_h_the_higher_version_runs_and_never_a_step_back(own, monkeypatch):
    joined(own)
    prog = alarm.here("alarm.py")

    def is_(v):
        with open(prog, encoding="utf-8") as f:
            text = f.read()
        with open(prog, "w", encoding="utf-8") as f:
            f.write(re.sub(r"(?m)^VERSION = \d+", f"VERSION = {v}", text))
    is_(alarm.VERSION + 5)
    assert alarm.join("mirror", "1.0.0")[0] == f"the alarm, version {alarm.VERSION + 5}"
    assert alarm.refresh() == alarm.version_of(prog) == alarm.VERSION + 5
    is_(0)
    assert alarm.refresh() == alarm.version_of(prog) == alarm.VERSION


def test_G22_1_P340_h_the_timer_stays_while_one_tool_stays_and_goes_with_the_last(own):
    joined(own)
    alarm.join("mirror", "1.0.0")
    hold()
    said, left = alarm.leave("pit-board")
    assert said == ["Windstorm's alarm stays: Mirror uses it"] and left == []
    assert all(os.path.isfile(p) for p, _ in alarm.timer_files())
    plan = alarm.leave("mirror", apply=False)
    assert plan[1] == [] and os.path.isdir(alarm.here("tools"))
    assert alarm.leave("mirror")[1] == []
    assert not os.path.exists(alarm.here()) and not any(os.path.exists(p) for p, _ in alarm.timer_files())
    assert os.listdir(hold_file.folder()) == ["pit-stop.load.json"]       # another tool's own file: never touched


def test_G22_1_P340_h_uninstall_takes_pit_board_out_of_the_alarm(home):
    ran = subprocess.run([sys.executable, "-c", "import sys;sys.path.insert(0,sys.argv[1]);from pitboard import cli,store;"
                          "store.ensure_home();cli.alarm_join()", ROOT], capture_output=True, text=True)
    assert ran.returncode == 0, ran.stderr
    census = leave.Census(False)
    leave.alarm_off(census, False, [store.home()])                        # P355: the alarm, and the family's folder
    assert [r[0] for r in census.rows] == ["would go", "would go"] and os.path.isdir(alarm.here())
    census = leave.Census(True)
    leave.alarm_off(census, True, [str(home / "another")])                # joined from a home this run does not take off
    assert census.rows == [] and os.path.isdir(alarm.here())
    leave.alarm_off(census, True, [store.home()])
    assert [r[0] for r in census.rows] == ["gone", "gone"] and census.code == 0 and not os.path.exists(alarm.here())


# ---------------------------------------------------------------- (i)

def test_G22_1_P340_i_a_notice_holds_no_name(own):
    now = time.time()
    ask("Maria must sign for the Blue project", severity="urgent", hours_ago=30.5, lane="marias-lane")
    cli.alarm_join()
    p = alarm.here("tools", "pit-board.json")                             # no installed version here: this checkout's
    argv = alarm.load(p)["asks"]
    assert argv[2] == os.path.join(store.home(), "pitboard", "launch.py")
    change(p, asks=argv[:2] + [os.path.join(ROOT, "pitboard", "launch.py")] + argv[3:])
    hold(now=now, detail=["session Blue of Maria"], cause=f"A file under {own} does not sync")
    text = "\n".join(alarm.run(now))
    assert "1 ask waits on you, for 30 hours. See: " in text, text
    for name in ("Maria", "Blue", "marias-lane", str(own)):
        assert name not in text
        with open(alarm.here("runs.log"), encoding="utf-8") as f:
            assert name not in f.read()
    assert "session Blue of Maria" in alarm.status(now)                   # the terminal and the page alone show it


def test_G22_1_P340_i_one_line_no_control_sign(own):
    now = time.time()
    hold(now=now, cause="a\nb\x1b[31mc\u202ed", step="x\ty")
    assert alarm.run(now) == ["1 waiting for 2 days: a b [31mc d. Next: x y"]


# ---------------------------------------------------------------- the program itself

def test_G22_1_P340_the_alarm_is_one_file_that_needs_nothing_of_pit_board(home):
    with open(alarm.__file__, encoding="utf-8") as f:
        text = f.read()
    names = {a.name.split(".")[0] for n in ast.walk(ast.parse(text)) if isinstance(n, ast.Import) for a in n.names}
    names |= {(n.module or "pitboard").split(".")[0] for n in ast.walk(ast.parse(text)) if isinstance(n, ast.ImportFrom)}
    assert names <= {"ctypes", "datetime", "fcntl", "hashlib", "html", "json", "msvcrt", "os", "pwd", "re", "shutil",
                     "subprocess", "sys", "textwrap", "time", "urllib", "winreg"}
    ran = subprocess.run([sys.executable, "-I", alarm.__file__, "run"], capture_output=True, text=True)
    assert ran.returncode == 0 and ran.stdout + ran.stderr == ""
    assert alarm.load(alarm.here("ran.json"))["version"] == alarm.VERSION


def test_G22_1_P340_adds_beside_a_looping_alarm_never_fail(own):
    """P373's fault must not come back: the alarm's own reading stops no write, on Windows too."""
    end, runs = threading.Event(), []
    ask(lane="busy")
    cli.alarm_join()

    def loop():
        while not end.is_set():
            r = subprocess.run([sys.executable, "-I", os.path.join(ROOT, "pitboard", "launch.py"), "alarm", "--waits"],
                               capture_output=True, text=True)
            runs.append(r.returncode)
            json.loads(r.stdout)
    t = threading.Thread(target=loop)
    t.start()
    try:
        for n in range(25):
            r = subprocess.run([sys.executable, "-I", os.path.join(ROOT, "pitboard", "launch.py"), "add", "--title",
                                f"ask {n}", "--suggested", "yes", "--severity", "urgent", "--lane", "busy"], capture_output=True, text=True,
                               env=dict(os.environ))
            assert r.returncode == 0 and "failed" not in r.stdout + r.stderr, r.stdout + r.stderr
            hold(f"h{n}")
            hold(f"h{n}")
    finally:
        end.set()
        t.join()
    assert len(runs) > 3 and set(runs) == {0}


def test_G22_1_P340_every_step_the_alarm_names_is_a_line_the_person_can_type(own, monkeypatch, capsys):
    """Seen 2026-12-22 on a Mac after a typed setup: "Off: alarm.py off", which no terminal runs. Every step carries the
    whole command, in the words of the system it stands on."""
    joined(own)
    said = [alarm.status()]
    assert alarm.main(["off"]) == 0
    said.append(alarm.status())
    assert alarm.main(["on"]) == 0 and alarm.main(["what"]) == 2
    said.append(capsys.readouterr().err)
    assert alarm.see() + " off" in said[0] and alarm.see() + " on" in said[1] and alarm.see() + " later" in said[2]
    for system in ("WINDOWS", "MAC", "LINUX"):
        monkeypatch.setattr(alarm, "WINDOWS", system == "WINDOWS")
        monkeypatch.setattr(alarm, "MAC", system == "MAC")
        said += [b.decode("utf-16" if p.endswith(".xml") else "utf-8") if isinstance(b, bytes) else b
                 for p, b in alarm.timer_files()]
    monkeypatch.setattr(alarm, "desktops", lambda: [])
    said.append(alarm.reach())
    for text in said:
        assert not re.search(r"(?<![\\/])\balarm\.py\b", text), text


# ---------------------------------------------------------------- what another program answers: three answers, never two

def on_system(monkeypatch, name):
    monkeypatch.setattr(alarm, "WINDOWS", name == "windows")
    monkeypatch.setattr(alarm, "MAC", name == "mac")


class Launchd:
    """launchctl as read on macOS 27 and 13: bootstrap answers 5 for a job already loaded, for one switched off by hand
    and for a broken file alike; print answers 113 for a job not loaded, and 112 (27) or 125 (13) with no desktop."""
    def __init__(self, loaded=False, desktop=True, refuses=False, slow=0, absent=112, dead=False):
        self.loaded, self.desktop, self.refuses, self.slow, self.absent, self.dead = loaded, desktop, refuses, slow, absent, dead

    def __call__(self, argv, timeout=20, **how):
        what = argv[1]
        if self.dead:
            return None, f"no answer in {timeout} s"
        if not self.desktop:
            return self.absent, "Could not find domain for user gui: 501"
        if what == "print":
            if self.loaded == "going":
                self.slow -= 1
                self.loaded = "going" if self.slow > 0 else False
            return (0, "state = running") if self.loaded else (113, "Could not find service")
        if what == "bootout":
            if not self.loaded:
                return 3, "Boot-out failed: 3: No such process"
            self.loaded = "going" if self.slow else False
            return 0, ""
        assert what == "bootstrap", argv
        if self.loaded or self.refuses:
            return 5, "Bootstrap failed: 5: Input/output error"
        self.loaded = True
        return 0, ""


def mac(monkeypatch, **how):
    on_system(monkeypatch, "mac")
    monkeypatch.setattr(alarm.time, "sleep", lambda s: None)
    monkeypatch.setattr(alarm.os, "getuid", lambda: 501, raising=False)
    d = Launchd(**how)
    monkeypatch.setattr(alarm, "start", d)
    return d


def test_G22_1_P340_g_on_a_mac_a_timer_is_said_only_when_launchd_holds_it(own, monkeypatch):
    """Seen on macOS 27: every failure of launchctl was told as "macOS starts it when you next sign in", also for a job
    the person had switched off."""
    plist, _ = (on_system(monkeypatch, "mac"), alarm.timer_files()[0])[1]
    mac(monkeypatch)
    assert alarm.timer_on() == (True, "a launch agent, while you are signed in")
    mac(monkeypatch, loaded=True, slow=3)                                # a second setup, the old one still going
    assert alarm.timer_on() == (True, "a launch agent, while you are signed in")
    for code in (112, 125):                                              # nobody at the screen: the one case for that sentence
        mac(monkeypatch, desktop=False, absent=code)
        assert alarm.timer_on() == (True, "a launch agent; macOS starts it when you next sign in at the screen")
        assert os.path.isfile(plist)
    os.unlink(plist)
    for how in ({"refuses": True}, {"dead": True}, {"loaded": True, "slow": 10 ** 6}):
        mac(monkeypatch, **how)
        ok, why = alarm.timer_on()
        assert ok is False and "sign in" not in why and why, (how, why)
        assert not os.path.exists(plist), how                            # else it starts at the next sign-in all the same
    alarm.save(plist, b"an earlier one")
    mac(monkeypatch, refuses=True)
    assert alarm.timer_on()[0] is False
    with open(plist, "rb") as f:
        assert f.read() == b"an earlier one"
    assert not alarm.plan("x")[0].startswith("keep")                     # a setup that failed is offered again


def test_G22_1_P340_g_on_a_mac_leaving_reads_back_that_the_timer_went(own, monkeypatch):
    d = mac(monkeypatch)
    joined(own)
    assert d.loaded is True and alarm.off() == [] and d.loaded is False
    for how, words in (({"loaded": True, "slow": 10 ** 6}, "is still there"), ({"dead": True}, "could not be read")):
        mac(monkeypatch)
        os.path.exists(alarm.here("off")) and os.unlink(alarm.here("off"))
        joined(own)
        mac(monkeypatch, **how)
        said, left = alarm.leave("pit-board")
        assert said == [] and len(left) == 1 and words in left[0], left
        assert os.path.isfile(alarm.here("tools", "pit-board.json"))     # the folder stays: a next uninstall tries again
    mac(monkeypatch, desktop=False)
    assert alarm.leave("pit-board")[1] == [] and not os.path.exists(alarm.here())


class Tasks:
    """schtasks: an exit of 1 for "not there" and for every error alike; only the whole list tells them apart."""
    def __init__(self, there, listed=0, one=1):
        self.there, self.listed, self.one, self.asked = there, listed, one, []

    def __call__(self, argv, timeout=20, **how):
        self.asked.append(argv[1:])
        if "/Delete" in argv:
            self.there = False
            return 0, ""
        if "/TN" in argv:
            return (0, "Ready") if self.there and self.one is not None else (self.one, "ERROR: Access is denied.")
        assert argv[1:] == ["/Query", "/FO", "CSV", "/NH"], argv
        rows = ['"\\Microsoft\\Other","N/A","Ready"'] + ([f'"\\{alarm.task_name()}","N/A","Ready"'] if self.there else [])
        return self.listed, "\r\n".join(rows) if self.listed == 0 else "ERROR: The service is not available."


class Reg:
    HKEY_CURRENT_USER = 1

    def __init__(self, error=None):
        self.error, self.gone = error, []

    def DeleteKey(self, root, key):
        if self.error:
            raise self.error
        self.gone.append((root, key))


@pytest.fixture
def windows(own, monkeypatch):
    on_system(monkeypatch, "windows")
    monkeypatch.setattr(alarm, "account", lambda: "kim")
    monkeypatch.setattr(alarm, "timer_files", lambda: [(alarm.here("task.xml"), b"x")])
    monkeypatch.setitem(sys.modules, "winreg", Reg())
    monkeypatch.setattr(alarm, "_name_off", NAME_OFF, raising=False)
    return own


def test_G22_1_P340_h_on_windows_an_error_is_never_taken_for_no_task(windows, monkeypatch):
    for tasks, left in ((Tasks(True), None), (Tasks(False), None), (Tasks(True, one=None), None),
                        (Tasks(False, listed=1), "could not be read"), (Tasks(True, listed=None, one=None), "could not be read")):
        alarm.save(alarm.here("tools", "pit-board.json"), {"form": 1, "tool": "pit-board", "version": "9", "asks": [], "env": {}})
        monkeypatch.setattr(alarm, "start", tasks)
        said, still = alarm.leave("pit-board")
        if left is None:
            assert still == [] and tasks.there is False and not os.path.exists(alarm.here())
        else:
            assert len(still) == 1 and left in still[0] and "Windstorm Alarm kim" in still[0], still
            assert os.path.isfile(alarm.here("tools", "pit-board.json"))


def test_G22_1_P340_h_on_windows_the_notices_name_goes_or_is_said_to_stay(windows, monkeypatch):
    monkeypatch.setattr(alarm, "start", Tasks(False))
    assert alarm.timer_off() == [] and sys.modules["winreg"].gone == [(1, alarm.APP)]
    monkeypatch.setitem(sys.modules, "winreg", Reg(FileNotFoundError()))
    assert alarm.timer_off() == []
    monkeypatch.setitem(sys.modules, "winreg", Reg(PermissionError()))
    left, = alarm.timer_off()
    assert "registry" in left and "PermissionError" in left


def test_G22_1_P340_g_two_accounts_with_letters_outside_ascii_have_two_task_names(windows, monkeypatch):
    names = []
    for who in ("Jörg", "Järg", "J_rg", "李明", "王芳"):
        monkeypatch.setattr(alarm, "account", lambda who=who: who)
        names.append(alarm.task_name())
        assert re.fullmatch(r"Windstorm Alarm [A-Za-z0-9._-]+", names[-1])
    assert len(set(names)) == 5 and names[2] == "Windstorm Alarm J_rg"


def test_G22_1_P340_g_a_windows_home_with_a_letter_outside_ascii_is_read_right(windows, monkeypatch):
    """Windows PowerShell writes into a pipe in the console's old code page: C:\\Users\\Jörg came out as another folder,
    and the alarm's line went into a new file there."""
    path = "C:\\Users\\Jörg\\Documents\\WindowsPowerShell\\profile.ps1"

    def start(argv, timeout=20, **how):
        page = "utf-8" if argv[-1].startswith("[Console]::OutputEncoding = ") and "UTF8" in argv[-1].split(";")[0] else "cp850"
        return 0, f"RemoteSigned\r\n{path}".encode(page).decode("utf-8", "replace")
    monkeypatch.setattr(alarm, "start", start)
    assert alarm.login_file() == (path, alarm.LOGIN_PS)
    monkeypatch.setattr(alarm, "start", lambda argv, timeout=20, **how: (0, "RemoteSigned\r\nC:\\Users\\J\ufffdrg\\profile.ps1"))
    assert alarm.login_file()[0] is None                                 # never a file at a path that was not read whole
    assert all("-Encoding UTF8" in x for x in re.findall(r"Get-Content[^;}]*", alarm.LOGIN_PS))


@pytest.mark.skipif(os.name != "nt", reason="Windows PowerShell's own pipe")
def test_G22_1_P340_g_powershell_answers_with_every_letter_whole():
    assert alarm._powershell("'Jörg Łukasz 李'", 60) == (0, "Jörg Łukasz 李")


@pytest.mark.skipif(os.name == "nt", reason="systemd")
def test_G22_1_P340_g_the_persons_own_manager_is_asked_never_the_callers_bus(own, monkeypatch, tmp_path):
    """A tmux server, or a login that ended, hands on a bus that is gone: systemd was then "not reached"."""
    on_system(monkeypatch, "linux")
    seen = []
    monkeypatch.setattr(alarm, "start", lambda argv, timeout=20, **how: seen.append(how["env"]) or (0, ""))
    monkeypatch.setenv("DBUS_SESSION_BUS_ADDRESS", "unix:path=/tmp/dbus-of-a-login-that-ended")
    monkeypatch.setenv("XDG_RUNTIME_DIR", "/run/user/0")
    monkeypatch.setattr(alarm, "RUN", str(tmp_path / "run"), raising=False)
    alarm._manager("daemon-reload")
    assert [("DBUS_SESSION_BUS_ADDRESS" in e, e["XDG_RUNTIME_DIR"]) for e in seen] == [(False, f"{tmp_path}/run/{os.getuid()}")]


@pytest.mark.skipif(os.name == "nt", reason="systemd's own files")
def test_G22_1_P340_g_signed_in_or_not_goes_by_the_accounts_name_not_its_folders(own, monkeypatch, tmp_path):
    import pwd
    on_system(monkeypatch, "linux")
    monkeypatch.setattr(alarm, "LINGER", str(tmp_path / "linger"), raising=False)
    os.makedirs(tmp_path / "linger")
    me = pwd.getpwuid(os.getuid()).pw_name
    monkeypatch.setattr(pwd, "getpwuid", lambda uid: type("P", (), {"pw_name": "kim", "pw_dir": str(own), "pw_shell": "/bin/bash"}))
    open(os.path.join(str(tmp_path / "linger"), os.path.basename(str(own))), "w").close()
    assert me and alarm.timer_on() == (True, "a systemd timer of yours, while you are signed in")
    open(os.path.join(str(tmp_path / "linger"), "kim"), "w").close()
    assert alarm.timer_on() == (True, "a systemd timer of yours, signed in or not")


@pytest.mark.skipif(os.name == "nt", reason="systemd")
def test_G22_1_P340_h_a_systemd_that_did_not_answer_is_asked_again_by_the_next_uninstall(own, monkeypatch):
    on_system(monkeypatch, "linux")
    joined(own)
    monkeypatch.setattr(os, "getuid", lambda: 1000, raising=False)            # Windows has none
    monkeypatch.setattr(alarm, "start", lambda argv, timeout=20, **how: (1, "Failed to connect to bus"))
    for _ in range(2):
        said, left = alarm.leave("pit-board")
        assert said == [] and len(left) == 1 and "windstorm-alarm.timer" in left[0], left
    monkeypatch.setattr(alarm, "start", lambda argv, timeout=20, **how: (0, ""))
    assert alarm.leave("pit-board")[1] == [] and not os.path.exists(alarm.here())
    assert not any(os.path.exists(p) for p, _ in alarm.timer_files())


def test_G22_1_P340_c_the_last_line_of_a_full_notice_is_true_on_this_computer(own, monkeypatch):
    """Where a new terminal says nothing (another shell, a policy that runs no profile), it named the terminal."""
    rows = "\n".join(["one short wait"] * 12)
    for system in ("windows", "linux"):
        on_system(monkeypatch, system)
        alarm.drop(alarm.here("login.json"))
        assert alarm.fit(rows).split("\n")[-1] == "And 5 more. To see all: " + alarm.see()
        alarm.save(alarm.here("login.json"), {"path": "x", "made": False})
        assert alarm.fit(rows).split("\n")[-1] == "And 5 more: a new terminal says how to see all"


def test_G22_1_P340_b_the_board_names_the_alarm_once_an_ask_is_a_day_old_and_none_was_set_up(own, capsys):
    def board():
        assert cli.main(["board", "--lane", "a-lane"]) == 0
        return " ".join(capsys.readouterr().out.split())
    words = "Pit Board can tell you what waits, on your desktop and with no session open: pitboard setup --minimal shows how"
    ask(severity="can-wait", hours_ago=90)
    ask(hours_ago=20)
    assert words not in board()                                          # nothing urgent has waited a day
    ask(hours_ago=25)
    assert board().count(words) == 1
    joined(own)
    assert words not in board()
    alarm.main(["off"])
    assert words not in board()                                          # the person said off: never asked again


# ---------------------------------------------------------------- seen on macOS 27, 2026-12-22

def test_G22_1_P340_g_a_timer_the_person_switched_off_is_never_said_as_on(own, monkeypatch):
    """Switched off under Login Items & Extensions, launchd let the job go; the files were there, and setup's plan said
    "keep (already on)"."""
    d = mac(monkeypatch)
    joined(own)
    assert alarm.plan("pit-board") == ["keep (already on)"]
    d.loaded = False
    assert not alarm.plan("pit-board")[0].startswith("keep")
    d.desktop = False                                                    # over ssh, nobody at the screen: the files are all there is
    assert alarm.plan("pit-board") == ["keep (already on)"]
    for system, answers in (("linux", (0, 1, None)), ("windows", (0, 1, None))):
        on_system(monkeypatch, system)
        monkeypatch.setattr(alarm, "account", lambda: "kim", raising=False)
        monkeypatch.setattr(alarm, "timer_files", lambda: [(alarm.here("t1"), b"x"), (alarm.here("t2"), b"x")])
        [alarm.save(p, b) for p, b in alarm.timer_files()]
        for code in answers:
            monkeypatch.setattr(alarm, "start", lambda argv, timeout=20, code=code, **how: (code, ""))
            assert alarm.plan("pit-board")[0].startswith("keep") is (code == 0), (system, code)


def test_G22_1_P340_g_where_no_timer_was_made_the_command_fails_and_the_person_hears_it(own, monkeypatch, capsys):
    mac(monkeypatch)
    joined(own)
    d = mac(monkeypatch, refuses=True)
    monkeypatch.setattr(alarm, "start", lambda argv, timeout=20, **how: (lambda r: (r[0], r[1] and r[1] + "\nTry re-running the "
                                                                                    "command as root"))(d(argv, timeout, **how)))
    assert alarm.main(["on"]) == 1
    said = capsys.readouterr().out
    assert said.startswith("NO timer: ") and "re-running" not in said and "launchctl enable" in said
    item, = setup.alarm_item()
    item.action = "\n".join(cli.alarm_join())
    heard = setup.must_hear([item], store.home())
    assert any(x.startswith("Pit Board's setup made no timer") for x in heard) and not any("makes a timer" in x for x in heard)


def test_G22_1_P340_g_on_a_mac_setup_says_beforehand_whose_the_systems_own_notice_is(own, monkeypatch):
    mac(monkeypatch)
    item, = setup.alarm_item()
    name = os.path.basename(sys.executable)
    for _ in range(2):                                                   # in the plan, and after it was made
        line, = [x for x in setup.must_hear([item], store.home()) if x.startswith("macOS ")]
        assert f'"{name}" can run in the background' in line and "that is this alarm" in line
        item.action = "\n".join(cli.alarm_join())


def test_G22_1_P340_d_an_alarm_that_does_not_run_is_shown_with_the_step_that_starts_it(own):
    joined(own)
    now = time.time()
    alarm.run(now - 7200)
    assert f"To start it again: {alarm.see()} on" in alarm.status(now)
    alarm.run(now)
    assert "To start it again" not in alarm.status(now + 60)


def test_G22_1_P340_g_a_timer_that_systemd_linked_but_did_not_start_leaves_no_link(own, monkeypatch):
    """`enable --now` makes its link first and starts the timer after: where the start fails, the unit files went back and
    the link stayed, pointing at nothing, and no later uninstall asked for it."""
    on_system(monkeypatch, "linux")
    monkeypatch.setattr(os, "getuid", lambda: 1000, raising=False)            # Windows has none
    (_, _), (unit, _) = alarm.timer_files()
    wants = os.path.join(os.path.dirname(unit), "timers.target.wants")
    link = os.path.join(wants, os.path.basename(unit))

    def start(argv, timeout=20, **how):
        if "enable" in argv:
            os.makedirs(wants, exist_ok=True)
            with open(link, "w") as f:                                   # a file: a link takes a right on Windows
                f.write(unit)
            return 1, "Failed to start windstorm-alarm.timer"
        if "disable" in argv:
            assert os.path.isfile(unit), "systemd reads the unit to know its links"
            os.unlink(link)
        return 0, ""
    monkeypatch.setattr(alarm, "start", start)
    ok, why = alarm.timer_on()
    assert ok is False and "Failed to start" in why
    assert os.listdir(wants) == [] and not os.path.exists(unit)
