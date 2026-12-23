"""Windstorm alarm: tells a person what has waited on them for a day. No agent, no model, no tokens.

One plain program on a timer of the person's own account (plan G22.1). Every Windstorm tool carries this file byte for
byte; the copy that runs is ~/.windstorm/alarm/alarm.py, the highest VERSION any tool brought, never a step back.
It reads ~/.windstorm/holds (HOLD-FILE.md, form 1) and never writes there, and it asks each tool that joined with a
command of its own (Pit Board: how many urgent and blocking asks wait). Its own files are all in ~/.windstorm/alarm.

  alarm.py                 what waits, when you were told and how, when it last ran
  alarm.py later [TIME]    quiet for 24 hours, or until TIME: 3h, 2d, "2026-12-24 09:00" (your own clock)
  alarm.py off | on        take the timer away, or make it again
  alarm.py send --command PROGRAM [WORD ...] | --address URL | --nothing
Only the timer and the tools use: run, join, leave. Standard library only.
"""
import datetime
import json
import os
import re
import shutil
import subprocess
import sys
import time

VERSION = 2                      # a whole number: the higher one runs. A change to this file raises it.
EVERY = 1200                     # the timer: every 20 minutes
DAY = 86400
AGAIN = 900                      # a stamp is old when it was late at one read and is late at one 15 minutes later
SLACK = 600                      # the timer's own play: 23 h 50 min after the last notice is a day later
FORM = 1                         # the newest form of a hold file this copy knows
LABEL = "ai.thewindstorm.alarm"
UNIT = "windstorm-alarm"
MARK = "# windstorm-alarm"
APP = r"Software\Classes\AppUserModelId\TheWindstorm.Alarm"      # in HKEY_CURRENT_USER: the name its notices carry
RUN, LINGER = "/run/user", "/var/lib/systemd/linger"
TOOL = re.compile(r"[a-z0-9][a-z0-9-]{0,63}")
WINDOWS, MAC = os.name == "nt", sys.platform == "darwin"
LOGIN = 'case $- in *i*) cat "$HOME/.windstorm/alarm/line" 2>/dev/null || :;; esac  ' + MARK
LOGIN_PS = 'if (Test-Path "$HOME\\.windstorm\\alarm\\line") { Get-Content -Encoding UTF8 "$HOME\\.windstorm\\alarm\\line" }  ' + MARK
TOAST = r"""$ErrorActionPreference = 'Stop'
$null = [Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime]
$null = [Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime]
$x = New-Object Windows.Data.Xml.Dom.XmlDocument
$x.LoadXml($env:WINDSTORM_TOAST)
$n = [Windows.UI.Notifications.ToastNotification]::new($x)
$k = 'HKCU:\Software\Classes\AppUserModelId\TheWindstorm.Alarm'
if (-not (Test-Path $k)) { $null = New-Item $k -Force; $null = New-ItemProperty $k DisplayName -Value 'Windstorm' }
$m = [Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier('TheWindstorm.Alarm')
$n.Tag = 'alarm'; $n.Group = 'windstorm'
$m.Show($n)
Start-Sleep -Milliseconds 1500
if ("$($m.Setting)" -like 'Disabled*') { Write-Output "notices are off: $($m.Setting)"; exit 3 }
"""


class Stop(Exception):
    """Said to the person in one line; nothing more was changed."""


# ---------------------------------------------------------------- places and small reads

def base():
    return os.environ.get("WINDSTORM_HOME") or os.path.join(os.path.expanduser("~"), ".windstorm")


def here(*name):
    return os.path.join(base(), "alarm", *name)


def _utc(t):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t))


def _epoch(text):
    """A UTC time as the hold files write it, or None."""
    m = re.fullmatch(r"(\d{4})-(\d\d)-(\d\d)T(\d\d):(\d\d):(\d\d)(?:\.\d+)?Z", text) if isinstance(text, str) else None
    try:
        return datetime.datetime(*map(int, m.groups()), tzinfo=datetime.timezone.utc).timestamp() if m else None
    except ValueError:
        return None


def clock(t):
    """A time on the person's own clock."""
    d = datetime.datetime.fromtimestamp(t)
    return f"{d:%Y-%m-%d} {d.hour % 12 or 12}:{d:%M %p}"


def span(s):
    s = max(0, int(s))
    n, word = (s // DAY, "day") if s >= 2 * DAY else (s // 3600, "hour") if s >= 3600 else (s // 60, "minute")
    return f"{n} {word}{'' if n == 1 else 's'}"


def clean(text, most):
    """One line with no control sign and no path of this account's home (an account's name can be a person's)."""
    text = " ".join(re.sub(r"[\x00-\x1f\x7f-\x9f\u2028\u2029\u202a-\u202e\u2066-\u2069]", " ", str(text)).split())
    h = os.path.expanduser("~")
    return (text.replace(h, "~") if len(h) > 3 else text)[:most]


def load(path, none=None):
    """A JSON object; `none` when it is not there. ValueError or OSError when it is there and could not be read."""
    for n in range(4):
        try:
            with open(path, "rb") as f:
                raw = f.read(65537)
            break
        except (FileNotFoundError, NotADirectoryError):
            return none
        except PermissionError:                          # Windows: its writer is moving it into place just now
            if not WINDOWS or n == 3:
                raise
            time.sleep(0.1)
    if len(raw) > 65536:
        raise ValueError("too long")
    got = json.loads(raw.decode("utf-8"))
    if not isinstance(got, dict):
        raise ValueError("not an object")
    return got


def own_folder(path):
    """A folder of the alarm's, 700. On Windows no mode is asked, so it takes the list of the folder it is made in:
    newer Pythons turn 700 there into a list that shuts an elevated window's folder to the person's ordinary ones."""
    if WINDOWS:
        os.makedirs(path, exist_ok=True)
    else:
        os.makedirs(path, mode=0o700, exist_ok=True)


def save(path, data, mode=0o600):
    """Whole or not at all: a temporary file beside it, then a rename."""
    if not isinstance(data, bytes):
        data = (json.dumps(data, ensure_ascii=True, sort_keys=True) + "\n").encode("ascii")
    own_folder(os.path.dirname(path))
    tmp = f"{path}.{os.getpid()}.tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_BINARY", 0), mode)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        for n in range(5):
            try:
                os.replace(tmp, path)
                return
            except PermissionError as e:       # 5 and 32: what Windows says of a file held or not to be written, as Pit
                if not WINDOWS or getattr(e, "winerror", 0) not in (5, 32) or n == 4:    # Board's leave.move_refused
                    raise
                time.sleep(0.2)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def drop(path):
    try:
        os.unlink(path)
    except (FileNotFoundError, NotADirectoryError):
        pass


def on_path(name):
    """A program's full path, from the PATH's whole folders alone: Windows looks in the current folder first for a bare
    name, and that folder may be somebody else's download (Pit Board's P294)."""
    folders = [f for f in os.environ.get("PATH", "").split(os.pathsep)
               if (re.match(r"[A-Za-z]:[\\/]|\\\\", f) if WINDOWS else f.startswith("/"))]
    if not WINDOWS:
        return shutil.which(name, path=os.pathsep.join(folders))
    ends = [""] if os.path.splitext(name)[1] else (os.environ.get("PATHEXT") or ".COM;.EXE;.BAT;.CMD").split(";")
    names = [name + e for e in ends]
    if re.match(r"[A-Za-z]:[\\/]|\\\\", name):
        return next((n for n in names if os.path.isfile(n)), None)
    if re.search(r"[\\/:]", name):
        return None
    return next((p for f in folders for n in names for p in [os.path.join(f, n)] if os.path.isfile(p)), None)


def start(argv, timeout=20, **how):
    """One program, no shell and no window: (exit code or None, what it wrote)."""
    if WINDOWS:
        how["creationflags"] = 0x08000000                # CREATE_NO_WINDOW
    if "input" not in how:
        how["stdin"] = subprocess.DEVNULL
    try:
        r = subprocess.run(argv, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=timeout, **how)
    except subprocess.TimeoutExpired:
        return None, f"no answer in {timeout} s"
    except (OSError, ValueError) as e:
        return None, f"could not start ({type(e).__name__})"
    return r.returncode, r.stdout.decode("utf-8", "replace").strip()


def _powershell(script, timeout, **how):
    """Windows' own PowerShell, answering in UTF-8. Into a pipe it writes in the console's old code page otherwise, and a
    home named Jörg came out as another folder."""
    exe = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "WindowsPowerShell", "v1.0", "powershell.exe")
    return start([exe, "-NoProfile", "-NonInteractive", "-Command",
                  "[Console]::OutputEncoding = New-Object Text.UTF8Encoding $false; " + script], timeout, **how)


# ---------------------------------------------------------------- (a), (e): what waits

def _word(skill):
    return " ".join(w.capitalize() for w in str(skill).split("-"))


def _hold(name, got, now, state):
    """One hold or `ran` file as a wait, or None (a `ran` file that is not old). ValueError: not to be read."""
    skill, stamped, every = got.get("skill"), _epoch(got.get("stamped")), got.get("every_s")
    newer = isinstance(got.get("form"), int) and got["form"] > FORM
    if not isinstance(skill, str) or not TOOL.fullmatch(skill) or not (newer or got.get("form") == FORM):
        raise ValueError("not a hold file")
    if stamped is None or stamped > now + 300 or not isinstance(every, int) or every < 0:
        raise ValueError("a time that is missing or still to come")
    late = now - stamped > max(3 * every, 3600)
    first = state["late"].get(name)
    if late:
        state["late"][name] = first = first if isinstance(first, (int, float)) and first <= now else now
    else:
        state["late"].pop(name, None)
    old = late and now - first >= AGAIN
    if got.get("kind") == "ran":
        if not old:
            return None
        return {"id": name, "group": name, "count": 1, "since": stamped, "due": now - stamped >= DAY, "detail": [],
                "cause": f"{_word(skill)}'s own program has not run since {clock(stamped)}",
                "step": f"Open a Claude Code session and ask it to look at {_word(skill)}"}
    if got.get("kind") != "hold":
        raise ValueError("not a hold file")
    since, count, after = _epoch(got.get("since")), got.get("count"), got.get("tell_after_h", 24)
    if since is None or since > now + 300:
        raise ValueError("a time that is missing or still to come")
    cause, step = clean(got.get("cause") or "", 120), clean(got.get("step") or "", 160)
    if newer:
        cause = (cause or "Something waits") + " (written by a newer Windstorm)"
    elif not cause or not step:
        raise ValueError("no cause or no step")
    if old:
        cause += f". The program that wrote this has not run since {clock(stamped)}"
    elif got.get("scope") == "machine":
        ends = _epoch(got.get("ends"))
        cause += (". A hold on the whole computer that names no end" if ends is None else
                  f". It should have ended at {clock(ends)}" if ends <= now else "")
    after = after if isinstance(after, int) and 0 <= after <= 720 else 24
    detail = got.get("detail") if isinstance(got.get("detail"), list) else []
    return {"id": name, "group": f"{skill} {cause}", "count": count if isinstance(count, int) and count > 0 else 1,
            "since": since, "due": now - since >= after * 3600, "cause": cause, "step": step,
            "detail": [clean(d, 120) for d in detail[:20]]}


def holds(now, state):
    """(waits, what could not be read) from the folder of hold files. A file gone since the list is a hold that ended."""
    folder, waits, unread = os.path.join(base(), "holds"), [], []
    try:
        names = sorted(n for n in os.listdir(folder) if n.endswith(".json"))
    except FileNotFoundError:
        names = []
    except OSError as e:
        return [], [f"the folder of hold files ({type(e).__name__})"]
    for n in names:
        try:
            got = load(os.path.join(folder, n))
            wait = None if got is None else _hold(n, got, now, state)
        except (OSError, ValueError, RecursionError) as e:
            unread.append(f"{clean(n, 80)} ({e if type(e) is ValueError else type(e).__name__})")
            continue
        if wait:
            waits.append(wait)
    for n in set(state["late"]) - set(names):
        del state["late"][n]
    return waits, unread


def tools():
    """The tools that joined: ({name: its file}, what could not be read)."""
    got, unread = {}, []
    try:
        names = sorted(n for n in os.listdir(here("tools")) if n.endswith(".json"))
    except FileNotFoundError:
        return {}, []
    except OSError as e:
        return {}, [f"the list of tools ({type(e).__name__})"]
    for n in names:
        try:
            one = load(here("tools", n))
        except (OSError, ValueError) as e:
            unread.append(f"tools/{clean(n, 80)} ({type(e).__name__})")
            continue
        if one is not None:
            got[n[:-5]] = one
    return got, unread


def asked(now):
    """What the tools' own commands say waits: each prints {"waits": [{"id", "since", "deadline"}], "one", "many",
    "see", "unread"}. Only the number, the longest wait and how to see them are ever used: a title can hold a name.
    "once" (may be absent): [{"id", "one", "many", "see", "detail"}], what is told in one notice and no more, and stays
    in the places that stay until the tool leaves it out; "detail" is for a terminal only."""
    waits, (joined, unread) = [], tools()
    for name, one in joined.items():
        argv = one.get("asks")
        if not argv:
            continue
        env = dict(os.environ, **{k: str(v) for k, v in (one.get("env") or {}).items()})
        code, out = start(argv, 60, env=env)
        try:
            got = json.loads(out.splitlines()[-1]) if code == 0 and out else None
            rows = [(str(w["id"])[:64], _epoch(w["since"]), _epoch(w.get("deadline"))) for w in got["waits"]]
            if any(since is None for _, since, _ in rows):
                raise ValueError
            lost, see = int(got.get("unread") or 0), clean(got.get("see") or "", 120)
            words = clean(got["one"], 40), clean(got["many"], 40)
            once = [(str(d["id"])[:64], (clean(d["one"], 60), clean(d["many"], 60)), clean(d["see"], 120),
                     [clean(x, 400) for x in d["detail"][:20]]) for d in got.get("once") or []]
        except (TypeError, KeyError, ValueError, IndexError):
            unread.append(f"what {_word(name)} asks of you ({'exit ' + str(code) if code else 'its answer'})")
            continue
        if lost:
            unread.append(f"{lost} of {_word(name)}'s lists")
        for ident, since, ends in rows:
            waits.append({"id": f"{name}:{ident}", "group": f"{name} asks", "count": 1, "since": since,
                          "due": now - since >= DAY or (ends is not None and ends - now < DAY), "ends": ends,
                          "cause": words, "step": see, "detail": []})
        for ident, says, way, detail in once:
            waits.append({"id": f"{name}:{ident}", "group": f"{name} {says[0]}", "count": 1, "since": now, "due": True,
                          "cause": says, "step": way, "detail": detail, "once": True})
    return waits, unread


def lines(waits, now):
    return [line for line, _ in told(waits, now)]


def told(waits, now):
    """(one line, its particulars) for each group of waits, the longest wait first: a number, the cause, the step. The
    particulars can hold names: for the page and a terminal only."""
    groups = {}
    for w in waits:
        groups.setdefault(w["group"], []).append(w)
    out = []
    for g in sorted(groups.values(), key=lambda g: min(w["since"] for w in g)):
        n, age, w = sum(w["count"] for w in g), span(now - min(w["since"] for w in g)), g[0]
        if isinstance(w["cause"], tuple):
            soon = sum(1 for w in g if w.get("ends") is not None and w["ends"] - now < DAY)
            late = f", {soon} due within a day or past due" if soon else ""
            wait = "" if w.get("once") else f", {'' if n == 1 else 'the longest '}for {age}{late}"
            line = f"{n} {w['cause'][0] if n == 1 else w['cause'][1]}{wait}. See: {w['step']}"
        else:
            line = f"{n} waiting for {age}: {w['cause']}. Next: {w['step']}"
        out.append((line, [d for w in g for d in w["detail"]]))
    return out


def others(now=None):
    """For Pit Board's page: ([(line, particulars)], what could not be read) of the hold files alone. Writes nothing."""
    now = time.time() if now is None else now
    waits, unread = holds(now, remembered()[0])
    return told([w for w in waits if w["due"]], now), unread


# ---------------------------------------------------------------- (b): the channels, each result written down

def desktops():
    """Linux: each message bus of this account that has a desktop, with the variables a notice needs."""
    found, uid = {}, os.getuid()
    for pid in filter(str.isdigit, os.listdir("/proc")):
        try:
            if os.stat(f"/proc/{pid}").st_uid != uid:
                continue
            with open(f"/proc/{pid}/environ", "rb") as f:
                its = dict(x.split("=", 1) for x in os.fsdecode(f.read()).split("\0") if "=" in x)
        except OSError:
            continue
        bus = its.get("DBUS_SESSION_BUS_ADDRESS", "")
        path = re.match(r"unix:path=([^,;]+)", bus)
        if (its.get("DISPLAY") or its.get("WAYLAND_DISPLAY")) and bus and not (path and not os.path.exists(path.group(1))):
            found.setdefault(bus, {k: its[k] for k in ("DISPLAY", "WAYLAND_DISPLAY", "XDG_RUNTIME_DIR",
                                                       "DBUS_SESSION_BUS_ADDRESS") if k in its})
    return list(found.values())


def fit(text):
    """The waits a notice has room for, the longest first; where more wait, its last line says how many and how to see
    them, so the system never cuts one unsaid. Eight lines; on a Mac also ten rows of 38 signs, all it shows opened."""
    import textwrap                                       # P86: here, for a redraw of a status line shows no notice
    rows = text.split("\n")
    way = ": a new terminal says how to see all" if os.path.exists(here("login.json")) else ". To see all: " + see()
    for n in range(min(len(rows), 8), 0, -1):
        some = rows if n == len(rows) else rows[:min(n, 7)] + [f"And {len(rows) - min(n, 7)} more{way}"]
        if not MAC or sum(len(textwrap.wrap(r, 38)) for r in some) <= 10:
            break
    return "\n".join(some)


def desktop(title, text):
    """A notice on each open desktop of this account: [the result of each]. A result says what the system answered,
    never that a person saw it."""
    if not own_home():                                   # a made or borrowed home never speaks on this account's screen
        return ["not shown (this is not the account's own home folder)"]
    import html
    text = fit(text)
    if WINDOWS:
        # each wait a text of its own in a group: a plain body is cut after four lines
        body = f"<text>{html.escape(title)}</text>" + "".join(
            f'<group><subgroup><text hint-style="body" hint-wrap="true">{html.escape(t)}</text></subgroup></group>'
            for t in text.split("\n"))
        toast = (f'<toast scenario="reminder"><visual><binding template="ToastGeneric">{body}</binding></visual>'
                 '<actions><action content="" arguments="dismiss" activationType="system"/></actions></toast>')
        code, out = _powershell(TOAST, 40, env=dict(os.environ, WINDSTORM_TOAST=toast))
        return ["handed to Windows" if code == 0 else f"not shown ({clean(out, 90) or code})"]
    if MAC:
        code, out = start(["/usr/bin/osascript", "-e", "on run argv", "-e",
                           "display notification (item 2 of argv) with title (item 1 of argv)", "-e", "end run",
                           title, text], 20)
        return ["handed to macOS" if code == 0 else f"not shown ({clean(out, 90) or code})"]
    open_, tool, done = desktops(), on_path("notify-send"), []
    if not open_:
        return ["no desktop is open"]
    if not tool:
        return ["notify-send is not on this computer"]
    for env in open_[:8]:
        code, out = start([tool, "-u", "critical", "-a", "Windstorm", title, html.escape(text, quote=False)], 10,
                          env=dict(os.environ, **env))
        done.append("handed to the desktop" if code == 0 else f"not shown ({clean(out, 90) or code})")
    return done


def send(title, text, own):
    """The one command or address the person chose: its result, or None when there is none."""
    if own.get("command"):
        code, out = start(own["command"], 60, input=f"{title}\n{text}\n".encode("utf-8"))
        return "the command ended with 0" if code == 0 else f"the command failed ({'exit ' + str(code) if code else out})"
    if own.get("address"):
        import urllib.request
        req = urllib.request.Request(own["address"], data=f"{title}\n{text}\n".encode("utf-8"),
                                     headers={"Content-Type": "text/plain; charset=utf-8", "User-Agent": "windstorm-alarm"})
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                return f"the address answered {r.status}"
        except Exception as e:  # noqa: BLE001 - every failure is a result, written down
            return f"the address failed ({getattr(e, 'code', None) or type(e).__name__})"
    return None


# ---------------------------------------------------------------- one whole run

class Lock:
    """One run at a time; the system lets go of it when a program dies."""
    def __enter__(self):
        own_folder(here())
        self.f = open(here("lock"), "a+b")
        for n in range(100):
            try:
                if WINDOWS:
                    import msvcrt
                    self.f.seek(0)
                    msvcrt.locking(self.f.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(self.f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                return self
            except OSError:
                time.sleep(0.1)
        self.f.close()
        raise Stop("another run of the alarm is not done yet")

    def __exit__(self, *_):
        self.f.close()


def remembered():
    """The alarm's own memory. One that cannot be read is begun anew, and the run's line says so."""
    try:
        got, note = load(here("state.json"), {}), ""
    except (OSError, ValueError) as e:
        got, note = {}, f" memory-unread:{type(e).__name__}"
    state = {k: got.get(k) if isinstance(got.get(k), dict) else {} for k in ("late", "later", "unread", "soon", "once")}
    state["told"] = got.get("told") if isinstance(got.get("told"), (int, float)) else None
    state["result"] = got.get("result") if isinstance(got.get("result"), list) else []
    state["owed"] = got.get("owed") is True                  # the last notice reached no desktop
    return state, note


def _reached(results):
    return any(r.startswith("handed") for r in results)


def run(now=None):
    """Read, tell when it is time, write down what was done. Returns the lines of the notice, or [] when none went."""
    now = time.time() if now is None else now
    with Lock():
        state, note = remembered()
        own = load(here("settings.json"), {})
        waits, unread = holds(now, state)
        more, lost = asked(now)
        waits, unread = waits + more, unread + lost
        first = {u: state["unread"].get(u, now) for u in unread}
        state["unread"] = first
        due = [w for w in waits if w["due"]]
        ids = {w["id"] for w in due}
        back = {i for i, t in state["later"].items() if t <= now and i in ids}          # later is over: told again
        state["later"] = {i: t for i, t in state["later"].items() if i in ids and i not in back}
        told = state["told"] if state["told"] is not None and state["told"] <= now else None
        loud = [w for w in due if w["id"] not in state["later"] and w["id"] not in state["once"]]
        blind = [f"Could not be read for {span(now - t)}: {u}" for u, t in first.items() if now - t >= DAY]
        # one notice a day; a deadline that would be past before the next one is told now, once
        soon = {w["id"]: w["ends"] for w in loud if w.get("ends") is not None and w["ends"] - now < DAY}
        new = [i for i, t in soon.items() if state["soon"].get(i) != t and told is not None and t < told + DAY]
        went, handed, text = [], False, lines(loud, now) + blind
        n = sum(w["count"] for w in loud) + len(blind)
        title = f"Windstorm: {n} thing{' waits' if n == 1 else 's wait'} for you"
        if text and (told is None or now - told >= DAY - SLACK or back or new):
            went, reached = text, desktop(title, "\n".join(text))
            state["result"] = [["desktop", r] for r in reached]
            r = send(title, "\n".join(text), own)
            state["result"] += [["command" if own.get("command") else "address", r]] if r else []
            state["told"], state["soon"], state["owed"] = now, soon, not _reached(reached)
            handed = r or _reached(reached)
        elif text and state["owed"]:                         # no desktop took it then: tried at each run until one does
            reached = desktop(title, "\n".join(text))
            if _reached(reached):
                went, handed, state["told"], state["soon"], state["owed"] = text, True, now, soon, False
                state["result"] = [["desktop", r] for r in reached] + [r for r in state["result"] if r[0] != "desktop"]
        if handed:                                           # told once, and no more; the last 200 are remembered
            state["once"].update({w["id"]: now for w in loud if w.get("once")})
            state["once"] = dict(sorted(state["once"].items(), key=lambda i: i[1])[-200:])
        state["owed"] = state["owed"] and bool(text)
        state["soon"] = {i: t for i, t in state["soon"].items() if i in ids}
        stay = lines(due, now) + [f"Could not be read: {u}" for u in unread]
        n, oldest = sum(w["count"] for w in due), min((w["since"] for w in due if not w.get("once")), default=None)
        save(here("waiting.json"), {
            "form": FORM, "kind": "waiting", "stamped": _utc(now), "every_s": EVERY, "count": n, "unread": len(unread),
            "longest": _utc(oldest) if oldest else None, "lines": stay})
        if stay:
            save(here("line"), f"{short(n, len(unread), oldest, now)} "
                               f"(read {clock(now)}). See: {see()}\n".encode("utf-8"))
        else:
            drop(here("line"))
        save(here("state.json"), state)
        said = "; ".join(f"{c}: {r}" for c, r in state["result"]) if went else "no notice"
        _log(f"{_utc(now)} v{VERSION} waits={len(waits)} due={len(due)} later={len(state['later'])} "
             f"unread={len(unread)}{note} {said}")
        save(here("ran.json"), {"form": FORM, "kind": "ran", "version": VERSION, "stamped": _utc(now), "every_s": EVERY})
    return went


def _log(line):
    """The file of whole runs: one line each, the last 1000 (two weeks)."""
    try:
        with open(here("runs.log"), encoding="utf-8", errors="replace") as f:
            kept = f.read().splitlines()[-999:]
    except FileNotFoundError:
        kept = []
    save(here("runs.log"), ("\n".join(kept + [line]) + "\n").encode("utf-8"))


def short(n, unread, longest, now):
    said = [f"{n} thing{' waits' if n == 1 else 's wait'} for you" + (f", the longest for {span(now - longest)}" if longest else "")] if n else []
    return "Windstorm: " + "; ".join(said + ([f"{unread} could not be read"] if unread else []))


def see():
    """The line that shows all of it, in words this system's terminal takes."""
    if WINDOWS:                                          # the timer's own Python (pythonw) writes nothing: its brother does
        py = re.sub(r"(?i)pythonw(\.exe)$", r"python\1", sys.executable)
        return f'& "{py}" -I "$HOME\\.windstorm\\alarm\\alarm.py"'
    return "python3 -I ~/.windstorm/alarm/alarm.py"


# ---------------------------------------------------------------- (b), (d): the places that stay

def staying(now=None):
    """For a status line and a session start: (one line or None, the time until which it stays true, the files it was
    read from). It says what waits, that the alarm has not run, or that it could not be read. Never raises."""
    now, files = time.time() if now is None else now, [here("ran.json"), here("waiting.json"), here("off"), here("late")]
    try:
        if os.path.exists(files[2]) or not os.path.isdir(here("tools")):
            return None, None, files
        ran = load(files[0], {})
        stamped = _epoch(ran.get("stamped"))
        if stamped is None or stamped > now + 300:
            made = os.stat(here("tools")).st_mtime               # joined a moment ago: its first run is still to come
            return (None, made + 3600, files) if not ran and now - made < 3600 else (
                "Windstorm's alarm: when it last ran could not be read", None, files)
        limit = stamped + max(3 * EVERY, 3600)
        if now > limit:                                          # late once, and still late 25 minutes later
            first = (load(files[3], {}) or {}).get("first")
            if not isinstance(first, (int, float)) or not limit < first <= now:
                first = now
                save(files[3], {"first": now})
            if now - first >= EVERY + 300:                       # one whole round of the timer after a computer wakes
                return f"Windstorm's alarm has not run since {clock(stamped)}", None, files
            limit = first + EVERY + 300
        got = load(files[1], {})
        n, unread, longest = int(got.get("count") or 0), int(got.get("unread") or 0), _epoch(got.get("longest"))
        if not n and not unread:
            return None, limit, files
        return short(n, unread, longest, now), min(limit, now + 3600), files
    except Exception as e:  # noqa: BLE001 - said, never "nothing waits"
        return f"Windstorm's alarm could not be read ({type(e).__name__})", None, files


# ---------------------------------------------------------------- (f), (g): the timer and the login line

def own_home():
    """Whether this home is the account's own. A timer belongs to the account: a made or borrowed home gets none."""
    try:
        if os.environ.get("WINDSTORM_HOME"):
            return False
        if WINDOWS:
            import ctypes
            from ctypes import wintypes
            buf, size, token = ctypes.create_unicode_buffer(1024), wintypes.DWORD(1024), wintypes.HANDLE()
            k, a = ctypes.WinDLL("kernel32"), ctypes.WinDLL("advapi32")
            k.GetCurrentProcess.restype = wintypes.HANDLE
            a.OpenProcessToken.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.POINTER(wintypes.HANDLE)]
            if not a.OpenProcessToken(k.GetCurrentProcess(), 8, ctypes.byref(token)):
                return False
            u = ctypes.WinDLL("userenv")
            u.GetUserProfileDirectoryW.argtypes = [wintypes.HANDLE, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
            ok = u.GetUserProfileDirectoryW(token, buf, ctypes.byref(size))
            k.CloseHandle(token)
            real = buf.value if ok else ""
        else:
            import pwd
            real = pwd.getpwuid(os.getuid()).pw_dir
        return bool(real) and os.path.realpath(real) == os.path.realpath(os.path.expanduser("~"))
    except Exception:  # noqa: BLE001 - not known to be: no timer
        return False


def account():
    """This account's name, from Windows itself: a name in the environment can be missing or another's."""
    import ctypes
    from ctypes import wintypes
    buf, size = ctypes.create_unicode_buffer(257), wintypes.DWORD(257)
    return buf.value if ctypes.WinDLL("advapi32").GetUserNameW(buf, ctypes.byref(size)) else "user"


def task_name():
    who = account() if WINDOWS else "user"
    plain = re.sub(r"[^A-Za-z0-9._-]", "_", who)
    if plain != who:                                     # two accounts of one computer never share a task
        import hashlib
        plain += "-" + hashlib.sha256(who.encode("utf-8", "replace")).hexdigest()[:8]
    return "Windstorm Alarm " + plain


def timer_files():
    """What the timer is made of on this system: [(path, bytes)]."""
    import html
    me, py = here("alarm.py"), sys.executable
    home = os.path.expanduser("~")
    if WINDOWS:
        quiet = os.path.join(os.path.dirname(py), "pythonw.exe")
        x = html.escape
        code, out = start([os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "whoami.exe"), "/user", "/fo",
                           "csv", "/nh"], 20)
        sid = re.search(r"S-1-[0-9-]+", out) if code == 0 else None      # by number: over ssh USERDOMAIN names no account
        user = f"<UserId>{sid.group(0)}</UserId>" if sid else ""
        return [(here("task.xml"), ('<?xml version="1.0" encoding="UTF-16"?>\n'
                 '<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">\n'
                 "<RegistrationInfo><Description>Windstorm: tells you what has waited on you for a day. Off: "
                 + x(see() + " off") + "</Description></RegistrationInfo>\n"
                 "<Triggers><TimeTrigger><StartBoundary>2026-01-01T00:00:00</StartBoundary><Enabled>true</Enabled>"
                 "<Repetition><Interval>PT20M</Interval></Repetition></TimeTrigger></Triggers>\n"
                 f'<Principals><Principal id="Author">{user}<LogonType>InteractiveToken</LogonType>'
                 "<RunLevel>LeastPrivilege</RunLevel></Principal></Principals>\n"
                 "<Settings><MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>"
                 "<DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries><StopIfGoingOnBatteries>false"
                 "</StopIfGoingOnBatteries><StartWhenAvailable>true</StartWhenAvailable>"
                 "<ExecutionTimeLimit>PT10M</ExecutionTimeLimit></Settings>\n"
                 f'<Actions Context="Author"><Exec><Command>{x(quiet if os.path.isfile(quiet) else py)}</Command>'
                 f'<Arguments>-I "{x(me)}" run</Arguments></Exec></Actions>\n</Task>\n').encode("utf-16"))]
    if MAC:
        words = "".join(f"<string>{html.escape(w)}</string>" for w in (py, "-I", me, "run"))
        return [(os.path.join(home, "Library", "LaunchAgents", LABEL + ".plist"),
                 ('<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" '
                  '"http://www.apple.com/DTDs/PropertyList-1.0.dtd">\n<plist version="1.0"><dict>\n'
                  f"<key>Label</key><string>{LABEL}</string>\n<key>ProgramArguments</key><array>{words}</array>\n"
                  f"<key>StartInterval</key><integer>{EVERY}</integer>\n<key>RunAtLoad</key><true/>\n"
                  "</dict></plist>\n").encode("utf-8"))]
    units = os.path.join(home, ".config", "systemd", "user")

    def q(word):
        return '"' + word.replace("%", "%%").replace("\\", "\\\\").replace('"', '\\"').replace("$", "$$") + '"'
    return [(os.path.join(units, UNIT + ".service"),
             ("[Unit]\nDescription=Windstorm: tells you what has waited on you for a day\n\n[Service]\nType=oneshot\n"
              f"ExecStart={q(py)} -I {q(me)} run\n").encode("utf-8")),
            (os.path.join(units, UNIT + ".timer"),
             ("[Unit]\nDescription=Windstorm's alarm, every 20 minutes\n\n[Timer]\nOnCalendar=*:0/20\nPersistent=true\n"
              "\n[Install]\nWantedBy=timers.target\n").encode("utf-8"))]


def _schtasks():
    return os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "schtasks.exe")


def _task():
    """Whether Windows has the alarm's task: (True, ""), (False, ""), or (None, why). Asked for one task it answers every
    error as it answers "not there"; the whole list tells them apart."""
    if start([_schtasks(), "/Query", "/TN", task_name()], 30)[0] == 0:
        return True, ""
    code, out = start([_schtasks(), "/Query", "/FO", "CSV", "/NH"], 60)
    if code != 0:
        return None, clean(out, 90) or f"exit {code}"
    return f'"\\{task_name()}"'.lower() in out.lower(), ""


def _agent(*first):
    """What launchd holds, after a bootout or a bootstrap when one is given: "on", "off", "no desktop", or why it could
    not be read. Their own exit codes do not say: 5 is "loaded already", "switched off by hand" and "a broken file"."""
    said = start(["/bin/launchctl", *first])[1] if first else ""
    for _ in range(25):                                  # an agent that was told to go is there for a moment more
        code, out = start(["/bin/launchctl", "print", f"gui/{os.getuid()}/{LABEL}"])
        if code != 0 or first[:1] != ("bootout",):
            break
        time.sleep(0.2)
    now = {0: "on", 113: "off", 112: "no desktop", 125: "no desktop"}.get(code)      # 112: macOS 27, 125: macOS 13
    return now or "unread", clean(((said if now else out).splitlines() or [""])[0], 90)


def _manager(*argv):
    """systemd's own manager of this account, reached by its folder: the bus a caller names may be of a login that ended."""
    env = dict(os.environ, XDG_RUNTIME_DIR=f"{RUN}/{os.getuid()}")
    env.pop("DBUS_SESSION_BUS_ADDRESS", None)
    return start(["systemctl", "--user", *argv], 30, env=env)


def timer_there():
    """Whether the system holds the timer now. A person can switch it off in the system's own settings: the files stay."""
    if WINDOWS:
        return _task()[0] is True
    if MAC:
        return _agent()[0] in ("on", "no desktop")       # with no desktop its file is all there is to read
    return all(_manager(ask, "--quiet", UNIT + ".timer")[0] == 0 for ask in ("is-enabled", "is-active"))


def _named():
    """macOS tells the person of a new timer by the name of its program: said before it does."""
    return [f"macOS shows a notice of its own, that \"{os.path.basename(sys.executable)}\" can run in the background: that is "
            "this alarm. Switched off there (System Settings, Login Items & Extensions), it tells you nothing."] if MAC else []


def timer_on():
    """Make the timer: (True, words) or (False, why). Never in a home that is not the account's own. Where none was made
    its files are again as they were."""
    if not own_home():
        return False, "this is not the account's own home folder, so no timer was made"
    was = []
    for path, data in timer_files():
        try:
            with open(path, "rb") as f:
                was.append((path, f.read()))
        except OSError:
            was.append((path, None))
        save(path, data, 0o644)
    ok, how = _timer_made()
    for path, data in [] if ok else was:
        drop(path) if data is None else save(path, data, 0o644)
    return ok, how


def _timer_made():
    if WINDOWS:
        code, out = start([_schtasks(), "/Create", "/TN", task_name(), "/XML", here("task.xml"), "/F"], 30)
        return (True, "a Windows task, while you are signed in") if code == 0 else (False, f"Windows made no task ({clean(out, 120)})")
    if MAC:
        dom = f"gui/{os.getuid()}"
        if _agent("bootout", f"{dom}/{LABEL}")[0] == "on":
            return False, "the launch agent that was here before did not go; sign out and in again, then run setup again"
        now, said = _agent("bootstrap", dom, timer_files()[0][0])
        if now == "on":
            return True, "a launch agent, while you are signed in"
        if now == "no desktop":
            return True, "a launch agent; macOS starts it when you next sign in at the screen"
        return False, (f"whether macOS took the launch agent could not be read ({said})" if now == "unread" else
                       f"macOS did not take the launch agent ({said}). If it was switched off by hand, this lets it in "
                       f"again: launchctl enable {dom}/{LABEL}")
    for argv in (["daemon-reload"], ["enable", "--now", UNIT + ".timer"]):
        code, out = _manager(*argv)
        if code != 0:
            if argv[0] == "enable":                      # it makes its link before it starts the timer
                _manager("disable", "--now", UNIT + ".timer")
            return False, f"systemd took no timer of yours ({clean(out, 120)})"
    return True, "a systemd timer of yours, " + ("signed in or not" if _lingers() else "while you are signed in")


def _lingers():
    """Whether this account's services stay on when it is signed out: systemd's note carries the account's name, which
    need not be its home folder's."""
    import pwd
    try:
        return os.path.exists(os.path.join(LINGER, pwd.getpwuid(os.getuid()).pw_name))
    except KeyError:
        return False


def timer_off():
    """Take the timer away: what could not be done, in words. An answer that could not be read is never "it is gone"."""
    left, files = [], [p for p, _ in timer_files()]
    if own_home():
        if WINDOWS:
            there, why = _task()
            if there:
                code, why = start([_schtasks(), "/Delete", "/TN", task_name(), "/F"], 30)
                there = code != 0
            if there is not False:
                left.append(f"the Windows task \"{task_name()}\" (" + ("" if there else "whether it is there could not be read: ")
                            + clean(why, 90) + ")")
            left += _name_off()
        elif MAC:
            now, said = _agent("bootout", f"gui/{os.getuid()}/{LABEL}")
            if now in ("on", "unread"):
                left.append(f"the launch agent {LABEL} (" + ("it is still there" if now == "on" else
                                                             f"whether it is there could not be read: {said}") + ")")
        elif os.path.exists(files[1]):
            code, out = _manager("disable", "--now", UNIT + ".timer")
            if code != 0:                                        # its files stay: the next try asks systemd again
                return [f"systemd's timer {UNIT}.timer ({clean(out, 90) or code})"]
    for path in files:
        try:
            drop(path)
        except OSError as e:
            left.append(f"{path} ({type(e).__name__})")
    if own_home() and not (WINDOWS or MAC):
        _manager("daemon-reload")
    return left


def _name_off():
    """The name its notices carry in Windows' registry."""
    import winreg
    try:
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, APP)
    except FileNotFoundError:
        pass
    except OSError as e:
        return [f"HKCU\\{APP} in the registry ({type(e).__name__})"]
    return []


def shell():
    """The shell a new terminal of this account starts, by its record: Pit Board's launcher hands on no SHELL."""
    import pwd
    try:
        return os.path.basename(pwd.getpwuid(os.getuid()).pw_shell)
    except KeyError:
        return ""


def login_file():
    """The file a new terminal of this person reads, and the alarm's line for it: (path, line), or (None, why)."""
    if WINDOWS:
        code, out = _powershell("Get-ExecutionPolicy; $PROFILE.CurrentUserAllHosts", 40)
        said = out.splitlines()
        if code != 0 or len(said) != 2 or "\ufffd" in out:
            return None, "PowerShell did not say which file a new window reads"
        if said[0].strip() not in ("RemoteSigned", "Unrestricted", "Bypass"):
            return None, f"PowerShell runs no such file here (its policy is {clean(said[0], 30)})"
        return said[1].strip(), LOGIN_PS
    name = {"zsh": ".zshrc", "bash": ".bash_profile" if MAC else ".bashrc"}.get(shell())
    return (os.path.join(os.path.expanduser("~"), name), LOGIN) if name else (None, "your shell is neither bash nor zsh")


def login_on():
    path, line = login_file()
    if not path:
        return f"none: {line}"
    path = os.path.realpath(path)
    try:
        with open(path, "rb") as f:
            was = f.read()
        mode = os.stat(path).st_mode & 0o777
        made = False
    except FileNotFoundError:
        was, mode, made = b"", 0o644, True
    except OSError as e:
        return f"none: {clean(path, 200)} could not be read ({type(e).__name__})"
    if MARK.encode() in was:                                              # a second setup: what the first one wrote down holds
        try:
            note = load(here("login.json"), {})
            made = note.get("path") == path and note.get("made") is True
        except (OSError, ValueError, AttributeError):
            made = False
    else:
        if was[:2] in (b"\xff\xfe", b"\xfe\xff"):
            return f"none: {clean(path, 200)} is not plain text"
        end = b"\r\n" if b"\r\n" in was else b"\n"
        try:
            save(path, was + (end if was and not was.endswith(b"\n") else b"") + line.encode("ascii") + end, mode)
        except OSError as e:
            return f"none: {clean(path, 200)} could not be written ({type(e).__name__})"
    save(here("login.json"), {"path": path, "made": made})
    return f"one line in {clean(path, 200)}"


def login_off():
    """Take exactly the alarm's own line out again."""
    try:
        note = load(here("login.json"))
        if not note:
            return []
        path = note["path"]
        with open(path, "rb") as f:
            was = f.read()
        now = b"".join(x for x in was.splitlines(True) if not x.rstrip().endswith(MARK.encode()))
        if not now.strip() and note.get("made"):
            os.unlink(path)
        elif now != was:
            save(path, now, os.stat(path).st_mode & 0o777)
    except FileNotFoundError:
        pass
    except (OSError, ValueError, KeyError) as e:
        return [f"the line that ends in \"{MARK}\" in the file your terminal reads ({type(e).__name__})"]
    drop(here("login.json"))
    return []


def reach():
    """What setup says of who would see a notice here, or None when a desktop is open or a command is set."""
    own = load(here("settings.json"), {})
    if own.get("command") or own.get("address") or WINDOWS or MAC:
        return None
    if desktops() and on_path("notify-send"):
        return None
    return ("No notice would reach you on this computer now: "
            + ("notify-send is not on it" if desktops() else "no desktop is open in this account")
            + ". What waits shows only where you look (Pit Board's page, the status line, a new session, a new terminal), "
              "until you choose a command or an address: " + see() + " send")


# ---------------------------------------------------------------- (h): joining and leaving

def version_of(path):
    """The VERSION in a copy of this file: None when there is no file. ValueError: it is there and says none."""
    try:
        with open(path, "rb") as f:
            m = re.search(rb"^VERSION = (\d+)\b", f.read(), re.M)
    except (FileNotFoundError, NotADirectoryError):
        return None
    if not m:
        raise ValueError("names no version")
    return int(m.group(1))


def put():
    """This copy into place when none is there or a lower one is. Returns the version that is there now."""
    try:
        there = version_of(here("alarm.py"))
    except ValueError:
        there = 0                                                # torn, or not this program: replaced
    if there is None or there < VERSION:
        with open(os.path.abspath(__file__), "rb") as f:
            save(here("alarm.py"), f.read(), 0o700)
        return VERSION
    return there


def refresh():
    """For a tool's session start: a higher copy replaces a lower one, where the tool joined. Makes no timer."""
    if os.path.exists(here("alarm.py")) and tools()[0]:
        return put()
    return None


def plan(tool):
    """What join() would do here, in short lines for a setup's plan; "keep ..." when there is nothing to do."""
    if os.path.exists(here("off")):
        return ["keep (off, as you left it)"]
    try:
        there = version_of(here("alarm.py"))
    except ValueError:
        there = None
    if tool in tools()[0] and (there or 0) >= VERSION and all(_same(p, d) for p, d in timer_files()) and timer_there():
        return ["keep (already on)"]
    path, line = login_file()
    none = reach()
    return ["a timer of your account: every 20 minutes a small program looks at what waits on you,",
            "with no agent and no tokens; once a day it tells you what has waited for 24 hours",
            f"one line in {clean(path, 200)}, so that a new terminal says it too" if path else
            f"a new terminal will not say it: {line}"] + _named() + ([none] if none else []) + [f"to turn it off: {see()} off"]


def _same(path, data):
    try:
        with open(path, "rb") as f:
            return f.read() == data
    except OSError:
        return False


def join(tool, version, asks=None, env=None, folder=None, files=None):
    """A setup the person agreed to: this copy or a higher one in place, the tool in the list, the timer and the login
    line made (not where the person said off). Returns the words for the person. `files`: the tool's own programs, in
    its `folder`: with all of them gone the tool is (P366)."""
    if not TOOL.fullmatch(tool):
        raise Stop("a tool's name is small letters, digits and dashes")
    v = put()
    save(here("tools", tool + ".json"), {"form": FORM, "tool": tool, "version": version, "asks": asks or [], "env": env or {},
                                           "folder": folder, "files": files or []})
    if os.path.exists(here("off")):
        return [f"the alarm, version {v}: off, as you left it"]
    return [f"the alarm, version {v}"] + on()


def on():
    drop(here("off"))
    ok, how = timer_on()
    said = ["timer: " + how, "a new terminal: " + login_on()] + _named() if ok else ["NO timer: " + how]
    none = reach()
    return said + ([none] if none else [])


def off():
    save(here("off"), {"since": _utc(time.time())})
    drop(here("line"))
    return timer_off() + login_off()


def _folders(apply):
    """P355: the family's two folders when the last tool leaves, a line each: taken when empty and no link, else why it
    stays. Hold files are their tools' own. A plan says the same and takes nothing."""
    said, went = [], {"alarm"} if not apply else set()
    for d in (os.path.join(base(), "holds"), base()):
        why = None
        try:
            st = os.lstat(d)
            if st.st_mode & 0o170000 == 0o120000 or getattr(st, "st_reparse_tag", 0) & 0x20000000:   # a junction too
                why = "it is a link"
            else:
                names = sorted(n for n in os.listdir(d) if d != base() or n not in went)
                if names and d != base():
                    names = sorted({_word(n.split(".")[0]) for n in names})
                if names:
                    one = " and ".join(clean(n, 60) for n in names[:3]) + (" and more" if len(names) > 3 else "")
                    why = (f"files of {one} are in it" if d != base() else
                           f"{one} {'is' if len(names) == 1 else 'are'} in it")
        except FileNotFoundError:
            continue
        except OSError as e:
            why = f"it could not be read ({type(e).__name__})"
        if apply and not why:
            try:
                os.rmdir(d)
            except OSError as e:
                why = f"it could not be taken away ({type(e).__name__})"
        if not why:
            went.add(os.path.basename(d))
        said.append(f"the folder {clean(d, 200)}" + (f" stays: {why}" if why else ", empty"))
    return said


def leave(tool, apply=True):
    """A tool's uninstall. The timer stays while another tool is here; the last one out takes all of it away. Returns
    (words, what is left)."""
    joined, unread = tools()
    if tool not in joined and not unread:
        return ([], [])
    others = [t for t in joined if t != tool]
    if others or unread:
        why = " and ".join(_word(t) for t in others) or "a tool whose file could not be read"
        if apply:
            drop(here("tools", tool + ".json"))
        return [f"Windstorm's alarm stays: {why} uses it"], []
    if not apply:
        return ["Windstorm's alarm: its timer, its line in the file your terminal reads, and its folder "
                + clean(here(), 200)] + _folders(False), []
    left = off()
    if left:
        return [], left                                         # its folder stays: it holds what is still to undo
    shutil.rmtree(here(), ignore_errors=True)
    return ["Windstorm's alarm: its timer, its line in the file your terminal reads, and its folder"] + _folders(True), (
        [clean(here(), 200)] if os.path.exists(here()) else [])


def gone(one):
    """P366: whether a joined tool was taken off by an uninstall that does not know the alarm (an older version's, run
    from a session opened before the update). True only when every program file it named is surely not there: its folder
    still holds something (the asks an uninstall keeps), or its name is gone from this home itself. A link that leads
    nowhere or an empty folder can be a drive that is away, and "could not be looked at" is never gone."""
    folder, files = one.get("folder"), one.get("files")
    if not (isinstance(folder, str) and isinstance(files, list) and files and all(isinstance(p, str) for p in files)):
        return False
    try:
        for p in files:
            try:
                os.lstat(p)
                return False
            except (FileNotFoundError, NotADirectoryError):
                pass
        try:
            os.lstat(folder)
        except FileNotFoundError:
            return os.path.samefile(os.path.dirname(folder), os.path.expanduser("~"))
        return bool(os.listdir(folder))
    except (OSError, ValueError):
        return False


def swept():
    """P366: takes the tools that are gone out of the alarm; True when the last one went and the alarm with it."""
    joined, unread = tools()
    left = [t for t, one in joined.items() if gone(one)]
    for t in left[:-1] if len(left) == len(joined) and not unread else left:
        drop(here("tools", t + ".json"))
    if not left or unread or len(left) < len(joined):
        return False
    if not (MAC and own_home()):
        leave(left[-1])                                          # what could not be taken away: tried at the next run
        return True
    drop(here("line"))
    if not login_off():                                          # launchd ends this very program with its agent: last
        for path, _ in timer_files():
            drop(path)
        shutil.rmtree(here(), ignore_errors=True)
        _folders(True)
        _agent("bootout", f"gui/{os.getuid()}/{LABEL}")
    return True


# ---------------------------------------------------------------- what the person types

def later(word=None, now=None):
    now = time.time() if now is None else now
    until = now + DAY
    if word:
        m = re.fullmatch(r"\+?(\d{1,4})([hd])", word.strip().lower())
        try:
            until = (now + int(m.group(1)) * (3600 if m.group(2) == "h" else DAY) if m else
                     datetime.datetime.strptime(word.strip(), "%Y-%m-%d %H:%M").timestamp())
        except ValueError:
            raise Stop('later takes a time like 3h, 2d or "2026-12-24 09:00"') from None
        if until <= now:
            raise Stop("that time is past")
    with Lock():
        state, _ = remembered()
        waits, _ = holds(now, state)
        ids = [w["id"] for w in waits + asked(now)[0] if w["due"]]
        if not ids:
            return "Nothing waits that you would be told of."
        state["later"].update({i: until for i in ids})
        save(here("state.json"), state)
    return f"Quiet about what waits now until {clock(until)}; then it is in the notice again. It still shows in the places that stay."


def choose(args):
    """send --command PROGRAM [WORD ...] | --address URL | --nothing"""
    own = load(here("settings.json"), {})
    own.pop("command", None)
    own.pop("address", None)
    if args[:1] == ["--command"] and len(args) > 1:
        program = on_path(args[1])
        if not program:
            raise Stop(f"not kept: {clean(args[1], 120)} is no program on your PATH; give its full path")
        own["command"] = [program] + args[2:]
    elif args[:1] == ["--address"] and len(args) == 2:
        if not re.match(r"https://|http://(localhost|127\.0\.0\.1)[:/]", args[1]):
            raise Stop("an address starts with https://")
        own["address"] = args[1]
    elif args != ["--nothing"]:
        raise Stop("send --command PROGRAM [WORD ...] | --address URL | --nothing")
    if args == ["--nothing"]:
        save(here("settings.json"), own)
        return "A notice goes to your desktop only."
    r = send("Windstorm: a try of the alarm", "You chose to be told here.", own)
    if "failed" in r:
        raise Stop(f"not kept: {r}")
    save(here("settings.json"), own)
    return f"Kept, and tried now: {r}. Each day's notice goes there too: numbers, causes and next steps, no names."


def status(now=None):
    now = time.time() if now is None else now
    if not os.path.isdir(here("tools")):
        return "Windstorm's alarm is not set up here."
    state, _ = remembered()
    waits, unread = holds(now, state)
    more, lost = asked(now)
    due = [w for w in waits + more if w["due"]]
    out = [x for line, more in told(due, now) for x in [line] + ["    " + d for d in more]]
    out = out + ["Could not be read: " + u for u in unread + lost] or ["Nothing has waited on you for a day."]
    quiet = [t for i, t in state["later"].items() if t > now]
    out += [f"Quiet about {len(quiet)} of them until {clock(max(quiet))} (you said later)."] if quiet else []
    out.append("Last notice: " + (clock(state["told"]) + "; " + "; ".join(f"{c}: {r}" for c, r in state["result"])
                                  if state["told"] else "none yet") + ".")
    ran = _epoch((load(here("ran.json"), {}) or {}).get("stamped"))
    out.append(f"The alarm is off. On again: {see()} on" if os.path.exists(here("off")) else
               f"Last run: {clock(ran)}; it runs every 20 minutes and has not since. To start it again: {see()} on"
               if ran and now > ran + max(3 * EVERY, 3600) else
               f"Last run: {clock(ran) if ran else 'none yet'}; it runs every 20 minutes. Off: {see()} off")
    return "\n".join(out)


def main(argv):
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8", errors="replace")
        except Exception:  # noqa: BLE001 - pythonw has no stream
            pass
    word, rest = (argv[0], argv[1:]) if argv else ("status", [])
    try:
        if word == "run" and not rest:
            if not swept() and not os.path.exists(here("off")):
                run()
        elif word == "status" and not rest:
            print(status())
        elif word == "later" and len(rest) < 2:
            print(later(*rest))
        elif word == "on" and not rest:
            if not tools()[0]:
                raise Stop("no Windstorm tool has set the alarm up here: run that tool's setup")
            said = on()
            print("\n".join(said))
            return 1 if said[0].startswith("NO timer") else 0
        elif word == "off" and not rest:
            left = off()
            print("\n".join(["Still there: " + x for x in left] or ["The alarm is off. Nothing will tell you what waits."]))
            return 1 if left else 0
        elif word == "send":
            print(choose(rest))
        elif word == "leave" and rest and rest[1:] in ([], ["--plan"]):
            said, left = leave(rest[0], apply=not rest[1:])
            print(json.dumps({"said": said, "left": left}))
            return 1 if left else 0
        else:
            print(re.sub(r"(?m)^  alarm\.py", lambda m: "  " + see(), __doc__.strip()), file=sys.stderr)
            return 2
    except Stop as e:
        print(f"alarm: {e}", file=sys.stderr)
        return 1
    except (OSError, ValueError) as e:
        print(f"alarm: stopped: {type(e).__name__}: {clean(e, 200)}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
