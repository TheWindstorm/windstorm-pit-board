"""G21.1: the README's first part says what the newest release does, never what is planned. Read 2026-12-22 at 0.1.6:
its status said "blueprint", and five of its lines promised what no code does (asks caught when the agent forgets, a
badge on the terminal tab, every machine in one list, a page that floats, new releases found by itself)."""
import os
import re
from datetime import datetime, timedelta, timezone

from pitboard import render

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NOT_BUILT = {                       # words of a promise no code keeps yet: what has to be built before they come back
    r"\bcaught even when\b": "the ask catcher (plan G8)",
    r"\bbadge on\b": "the tab badge (plan G12)",
    r"\bon every machine\b": "the hub (plan G14)",
    r"\bfloat on top\b": "the floating page (plan G15.7)",
    r"\bfinds new releases\b|\balways up to date\b": "the updater (plan G21.3)",
    r"\bstatus: blueprint\b": "nothing: releases are out",
}


def _text(name):
    with open(os.path.join(ROOT, name), encoding="utf-8") as f:
        return f.read()


def test_G21_1_the_readmes_status_names_the_newest_release_and_its_day():
    version, day = re.search(r"^## (\d+\.\d+\.\d+) \((\d{4}-\d{2}-\d{2})\)$", _text("CHANGELOG.md"), re.M).groups()
    status = re.findall(r"^> \*\*Status: (.*?)\*\*", _text("README.md"), re.M)
    assert status == [f"{version}, released {day}."], status


def test_G21_1_the_readme_claims_nothing_that_is_not_built():
    top = _text("README.md").split("\n## Install and update", 1)[0].replace("**", "")
    said = [(m.group(0), what) for words, what in NOT_BUILT.items() for m in re.finditer(words, top, re.I)]
    assert said == []


def test_G21_1_the_readmes_status_line_example_is_what_the_status_line_prints():
    now = datetime(2026, 12, 22, 12, tzinfo=timezone.utc)

    def ask(n, kind):
        return {"ask": f"A{n}", "uid": f"u{n}", "status": "open", "kind": kind, "severity": "blocking",
                "asked_at": (now - timedelta(days=2, hours=n)).strftime("%Y-%m-%dT%H:%M:%S.000Z")}

    line = render.status_segment({"asks": [ask(1, "decision"), ask(2, "decision"), ask(3, "hand")]}, now, plain=True)
    line = re.sub(r"^(\S+) [A-Z-]+ ", r"\1 ", line)                       # the colour stands in place of the flag's word
    assert re.search(r"one short segment on the status line \(`([^`]+)`\)", _text("README.md")).group(1) == line
