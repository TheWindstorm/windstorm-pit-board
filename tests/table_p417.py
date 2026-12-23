"""P417: what comes of a typed `ok A1` where the installed code is damaged. Two tables, each cell one real run of the
prompt's hook line in a made home:

- `cells`: every file of pitboard/ closed to this account, cut in half, cut between two functions, empty, null bytes, or
  not there; with no code kept compiled (cold) and with it (warm).
- `faults`: every function that runs for a typed answer made to raise at its first call, in whole code.

Each cell ends `told` (recorded, and the agent is told so), `said` (one line on the screen, exit 1, and what it says
of the record is true) or `agent` (the agent is told that the answer was not recorded, or that this is not known, and
that it is to tell the operator: P282, P287, P302). Anything else is the fault this row is about.

As a program it runs both tables whole: python3 tests/table_p417.py [sh|powershell]
"""
import collections
import json
import os
import re
import shutil
import subprocess
import sys
import time

import hookline
from conftest import unreadable
from scratch import scratch_env
from test_g7_0_p238_each_hook_line_runs_in_sh_and_in_windows_powershell import LINES, run

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FILES = sorted(n for n in os.listdir(os.path.join(ROOT, "pitboard")) if n.endswith(".py"))
CUTS = {"half": lambda d: d[:len(d) // 2], "empty": lambda d: b"", "null bytes": lambda d: b"\0" * len(d),
        "between two functions": lambda d: d[:d.rfind(b"\n\n\n", 0, len(d) * 2 // 3) + 1]}            # it still compiles
HOWS = ["closed", "missing", *CUTS]
START = json.dumps({"session_id": "s1", "source": "startup", "hook_event_name": "SessionStart"})
SAYS = {"nothing": re.compile(r"Pit Board (recorded nothing: |cannot read its own file )"),
        "ran to no end": re.compile("Pit Board did not run its own file to the end "),       # no word on the record
        "recorded": re.compile("Pit Board recorded your answer but could not tell your agent "),
        "not known": re.compile("It is not known whether Pit Board recorded your answer ")}
TOLD = re.compile("approved A1|declined A1|A1 (approved|declined)")


def typed(text):
    return json.dumps({"session_id": "s1", "prompt": text, "hook_event_name": "UserPromptSubmit"})


def damage(path, how):
    """Damage the file; returns what makes it whole again."""
    if how == "closed":
        return unreadable(path)
    was = path.read_bytes()
    if how == "missing":
        path.unlink()
    else:
        path.write_bytes(CUTS[how](was))
    return lambda: path.write_bytes(was)


def env_of(home, ver):
    return dict(scratch_env({"HOME": str(home), "USERPROFILE": str(home), "PATH": os.environ["PATH"],
                             "PYTHONDONTWRITEBYTECODE": "1"}), CLAUDE_PLUGIN_ROOT=str(ver))


def hook(shell, home, ver, event, given):
    return run(shell, LINES[event], env_of(home, ver), given)


def recorded(pb):
    return '"answered"' in (pb / "lanes" / "session-s1.jsonl").read_text(encoding="utf-8")


def judge(r, pb):
    """`told`, `said`, `agent`, or what is wrong."""
    out, err, kept = r.stdout.decode("utf-8"), r.stderr.decode("utf-8"), recorded(pb)
    if r.returncode == 0 and kept and TOLD.search(out) and not err:
        return "told"
    claim = [k for k, v in SAYS.items() if v.match(err)]
    if (r.returncode == 1 and len(err.splitlines()) == 1 and claim and "Next step: " in err[:150]
            and (claim[0] in ("not known", "ran to no end") or kept == (claim == ["recorded"]))):
        return "said"
    if r.returncode == 0 and not err and re.search("[Tt]ell the operator|told the operator", out) and re.search(
            "not known whether|could not read what Claude Code handed it" + "|not recorded" * (not kept), out):
        return "agent"
    return f"{'UNTOLD' if kept else 'LOST'}: exit {r.returncode}, {out[-150:]!r}, {err[-300:]!r}"


class Homes:
    """The made home as a session with one open ask leaves it, put back before each cell."""

    def __init__(self, home, pb, ver, shell):
        self.home, self.pb, self.ver, self.shell = home, pb, ver, shell
        (pb / "config.json").write_text("{}", encoding="utf-8")
        assert hook(shell, home, ver, "session-start", START).returncode == 0
        r = subprocess.run([sys.executable, "-I", str(ver / "pitboard" / "launch.py"), "add", "--lane", "session-s1",
                            "--title", "one", "--suggested", "yes"], env=env_of(home, ver), capture_output=True,
                           timeout=60)
        assert r.returncode == 0 and b"A1 " in r.stdout, r
        for _ in range(2):
            assert hook(shell, home, ver, "user-prompt-submit", typed("hello")).returncode == 0
        self.kept = home / "kept"
        shutil.copytree(pb, self.kept, symlinks=True)

    def back(self, warm=True):
        shutil.rmtree(self.pb)
        shutil.copytree(self.kept, self.pb, symlinks=True)
        compiled = list((self.pb / "update" / "generation-shown").glob("compiled-*"))
        assert compiled, "nothing was kept compiled, so `warm` would say nothing"
        for f in compiled * (not warm):
            f.unlink()


def cells(homes, hows=HOWS, files=FILES, warms=(False, True)):
    """{(file, how, "warm" or "cold"): judge's word}"""
    found = {}
    for how in hows:
        for n in files:
            for warm in warms:
                homes.back(warm)
                give_back = damage(homes.ver / "pitboard" / n, how)
                try:
                    r = hook(homes.shell, homes.home, homes.ver, "user-prompt-submit", typed("ok A1"))
                finally:
                    give_back()
                found[n, how, "warm" if warm else "cold"] = judge(r, homes.pb)
    return found


# Around the hook line's own program: counts the functions of Pit Board's code in the order of their first call, and
# makes the one asked for raise there, as a fault in its first line would.
PLANT = """
import json, os, sys
want, seen, to = json.loads(os.environ["FAULT"]), [], os.environ["SEEN"]
def look(frame, event, arg):
    code = frame.f_code
    file = code.co_filename.replace(chr(92), "/")
    if event != "call" or not ("<pitboard>" in file or "/pitboard/" in file) or code.co_name[0] == "<" and code.co_name != "<module>":
        return
    at = [os.path.basename(file), code.co_name, code.co_firstlineno]
    if at in seen:
        return
    seen.append(at)
    if want == "list":
        with open(to, "a") as f:
            f.write(json.dumps(at) + chr(10))
    elif want[:3] == at:
        raise {"OSError": OSError(13, "planted"), "RuntimeError": RuntimeError("planted")}[want[3]]
sys.setprofile(look)
"""


def planted(homes, want, seen, answer):
    env = dict(env_of(homes.home, homes.ver), FAULT=json.dumps(want), SEEN=str(seen))
    return subprocess.run([sys.executable, "-I", "-c", PLANT + hookline.RUN,
                           str(homes.ver / "pitboard" / "launch.py"), "hook", "user-prompt-submit"],
                          input=typed(answer).encode(), env=env, capture_output=True, timeout=60)


def faults(homes, answer="ok A1", errors=("RuntimeError", "OSError"), every=1):
    """{(answer, file, function, line, error): judge's word}"""
    seen = homes.home / "seen.jsonl"
    homes.back()
    assert judge(planted(homes, "list", seen, answer), homes.pb) == "told"
    on_the_road = [json.loads(x) for x in seen.read_text(encoding="utf-8").splitlines()]
    seen.unlink()
    assert len(on_the_road) > 100, on_the_road
    found = {}
    for at in on_the_road[::every]:
        for error in errors:
            homes.back()
            found[(answer, *at, error)] = judge(planted(homes, [*at, error], seen, answer), homes.pb)
    return found


def bad(found):
    return {k: v for k, v in found.items() if v not in ("told", "said", "agent")}


def main(shell="sh"):
    import tempfile
    from pathlib import Path

    from test_g6_2_p64_version_says_what_is_there import V, stablecopy
    with tempfile.TemporaryDirectory(prefix="p417") as tmp:
        home = Path(tmp) / "home"
        ver = home / ".claude" / "plugins" / "cache" / "thewindstorm" / "windstorm-pit-board" / V
        for d in ("pitboard", "bin", "hooks"):
            shutil.copytree(os.path.join(ROOT, d), ver / d, ignore=shutil.ignore_patterns("__pycache__"))
        pb = home / ".pitboard"
        for rel, mode in stablecopy.FILES:
            (pb / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(os.path.join(ROOT, rel), pb / rel)
        (pb / "logs").mkdir()
        (home / ".claude" / "plugins" / "installed_plugins.json").write_text(json.dumps({"version": 2, "plugins": {
            "windstorm-pit-board@thewindstorm": [{"scope": "user", "installPath": str(ver), "version": V}]}}))
        homes, wrong = Homes(home, pb, ver, shell), 0
        for name, table, *more in (("damaged files", cells), *(("a fault in whole code", faults, answer)
                                                                for answer in ("ok A1", "no A1", "pb ok A1"))):
            t = time.monotonic()
            found = table(homes, *more)
            print(f"{name}, {shell}: {len(found)} cells in {time.monotonic() - t:.0f} s:",
                  dict(collections.Counter(v.split(":")[0] for v in found.values())))
            for k, v in found.items():
                if table is cells or k in bad(found):
                    print("  ", *k, "->", v)
            wrong += len(bad(found))
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
