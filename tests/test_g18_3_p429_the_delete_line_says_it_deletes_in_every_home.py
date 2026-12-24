"""P429 (G18.3): the line that deletes the asks is one home's own copy, and its run deletes the asks of every home it
finds. Where there is more than one, that is said before the line, with the way to keep one home's.

Seen 2026-12-23 on Linux with two homes, each with asks: the plan gives each home a paragraph of its own, "They are yours.
To delete them too, run this", and either line, typed, asks for the count of both and deletes both. The question named
each home with its count; the sentence before the line spoke of one."""
import hashlib
import json
import os
import select
import subprocess
import time

import pytest

import test_g10_4_p362_an_older_setups_wrapper_is_said as P362
from conftest import as_agent, stand_in_claude
from scratch import scratch_env

NT = os.name == "nt"
SAID = ("Pit Board has 2 homes with asks or a log on this computer. The line below can delete those of all 2: it names each "
        "home with its count before you type anything. To keep one home's, run the plain --apply instead, which keeps them "
        "all, and then delete the other home's folder yourself.")
STAND_IN = """#!/usr/bin/env python3
import json, os, sys
p = os.path.expanduser("~/.claude/plugins/installed_plugins.json")
if sys.argv[1:3] == ["plugin", "uninstall"]:
    d = json.load(open(p))
    d["plugins"].pop(sys.argv[3], None)
    json.dump(d, open(p, "w"))
"""


class Two:
    """The default home with one ask, and a second one, named by PITBOARD_HOME at setup, with two."""
    def __init__(self, tmp):
        self.w = P362.World(tmp, own="echo mine")
        self.second = self.w.home / "other pb"
        stand_in_claude(tmp / "stand-in", STAND_IN)
        self.path = os.pathsep.join([str(tmp / "stand-in"), os.environ["PATH"]])

    def env(self, **more):
        return scratch_env({"HOME": str(self.w.home), "USERPROFILE": str(self.w.home), "PATH": self.path, "COLUMNS": "100",
                            "PITBOARD_TZ": "America/New_York", "PITBOARD_MACHINE": "studio-1", **more})

    def run(self, *argv, stdin="", home=None, **more):
        argv, env = as_agent([(home or self.w.pb) / "bin" / "pitboard", *argv], self.env(**more))
        r = subprocess.run(argv, env=env, input=stdin, capture_output=True, encoding="utf-8", cwd=str(self.w.home),
                           timeout=120)
        assert r.returncode == 0, (argv, r.stdout, r.stderr)
        return r.stdout

    def set_up_the_second(self):
        var = {"PITBOARD_HOME": str(self.second)}
        self.run("setup", "--minimal", "--apply", **var)
        for title in ("Second?", "Third?"):
            self.run("add", "--lane", "walk-one", "--words", "-", stdin=f"check: \u00e9\u2713\ntitle: {title}\nsuggested: Yes\n",
                     **var)

    def everything(self):
        return {os.path.join(d, f): hashlib.sha256(open(os.path.join(d, f), "rb").read()).hexdigest()
                for top in (self.w.pb, self.second, self.w.home / ".claude") for d, _, fs in os.walk(top) for f in fs}


@pytest.fixture
def two(tmp_path):
    return Two(tmp_path)


def test_G18_3_P429_the_plan_says_before_each_delete_line_that_it_deletes_in_every_home(two):
    one = " ".join(two.run("uninstall").split())
    assert "To delete them too, run this" in one and "homes with asks" not in one, one
    two.set_up_the_second()
    for plan in (two.run("uninstall"), two.run("uninstall", home=two.second)):
        plan = " ".join(plan.split())
        assert plan.count("They are yours. To delete them too, run this") == 2, plan
        assert plan.count(SAID + " They are yours. To delete them too, run this") == 2, plan


def test_G18_3_P429_the_plain_apply_keeps_the_asks_of_both(two):
    two.set_up_the_second()
    two.run("uninstall", "--apply")
    for home, title in ((two.w.pb, "Merge it?"), (two.second, "Second?")):
        assert title in (home / "lanes" / "walk-one.jsonl").read_text(encoding="utf-8"), home


@pytest.mark.skipif(NT, reason="no pty on Windows: the count is typed at a terminal")
@pytest.mark.parametrize("which", ["the default home's line", "the second home's line"])
def test_G18_3_P429_either_line_asks_for_the_count_of_both_and_only_that_count_deletes(two, which):
    import pty
    two.set_up_the_second()
    before, home = two.everything(), two.second if "second" in which else two.w.pb

    def typed(answer):
        ours, theirs = pty.openpty()
        p = subprocess.Popen([str(home / "bin" / "pitboard"), "uninstall", "--apply", "--delete-asks-and-log"], env=two.env(),
                             cwd=str(two.w.home), stdin=theirs, stdout=theirs, stderr=theirs)
        os.close(theirs)
        said, end, given = b"", time.monotonic() + 90, False
        while time.monotonic() < end:
            if select.select([ours], [], [], 0.2)[0]:
                try:
                    part = os.read(ours, 65536)
                except OSError:                              # Linux: the last writer is gone
                    break
                if not part:
                    break
                said += part
            elif p.poll() is not None:
                break
            if not given and said.endswith(b"change nothing: "):
                given = os.write(ours, answer + b"\n") > 0
        code = p.wait(timeout=30)
        os.close(ours)
        assert given and code == 0, said
        return said.decode("utf-8")
    for wrong in (b"no", b"1", b"2"):                        # each home's own count is not the count of both
        said = typed(wrong)
        assert "at ~/.pitboard, after" in said and "at ~/other pb, after" in said and "Type 3 " in said, said
        assert two.everything() == before, wrong
    typed(b"3")
    assert not two.w.pb.exists() and not two.second.exists()
    assert json.loads((two.w.home / ".claude" / "settings.json").read_text()) == {
        "statusLine": {"type": "command", "command": "echo mine"}}
