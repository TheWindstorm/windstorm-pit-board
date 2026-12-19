"""P198 (G10.2): on every system, the count's link is an address the system's own file opener reads as the page's
path. Turned back into a path, it names the page Pit Board wrote: on Windows (a drive and backslashes) as on Linux and
macOS.

Seen 2026-12-05 on CI's Windows runner, and 2026-12-06 on a Windows 11 laptop in the real segment's own bytes: the
address was 'file://' with the computer's name and the page's Windows path, encoded, run together
(file://<name>C%3A%5CUsers%5C...%5C.pitboard%5Cviews%5Casks.html). It names no file and opens nothing.

The home here has a space, a percent sign and a letter outside ASCII in its path; on Windows it sits on a drive, with
backslashes, as on that laptop. The link is read back by the reader Python has for this system's file addresses
(url2pathname), and the page is opened at what it names.
"""
import json
import os
import socket
from urllib.parse import urlsplit
from urllib.request import url2pathname

import pytest

from pitboard import cli
import test_g10_2_p88_the_count_is_a_door as door

LANE = ("00000000-0000-4000-8000-000000000198", "Web Shop")
TITLE = "Which region goes first?"


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    """The home of P88's test: a space, a percent sign and a letter outside ASCII in its path."""
    pb = tmp_path / "pb home 100% né"
    monkeypatch.setenv("PITBOARD_HOME", str(pb))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("PITBOARD_MACHINE", "studio-1")
    monkeypatch.setenv("PITBOARD_TZ", "America/New_York")
    monkeypatch.setenv("CLAUDE_ENV_FILE", str(tmp_path / "env.sh"))
    for k in ("PITBOARD_LANE", "CLAUDE_CODE_SESSION_ID", "TMUX_PANE", "COLUMNS", "NO_COLOR"):
        monkeypatch.delenv(k, raising=False)
    (tmp_path / "home").mkdir()
    return pb


def link_of(home):
    """The lane's count in the status line, with one ask open: (the link's address, the page's path)."""
    lane = door.lane_of(LANE)
    door.run("add", "--lane", lane, "--kind", "question", "--title", TITLE, "--suggested", "eu")
    seg = door.run("status", "--lane", lane, stdin="{}")
    found = door.LINK.findall(seg)
    assert len(found) == 1, f"the status line holds no link, or more than one: {seg!r}"
    return found[0][0], os.path.join(str(home), "views", "asks.html"), lane


def read_back(address):
    """What this system's own reader of file addresses makes of the link: the path it names. On Windows a name
    before the path names another computer's share (\\\\name\\...), so it is read as part of the path there."""
    parts = urlsplit(address)
    assert parts.scheme == "file", f"the link is not a file address: {address!r}"
    host = parts.netloc
    if os.name == "nt" and host not in ("", "localhost"):
        return url2pathname("//" + host + parts.path)
    return url2pathname(parts.path)


def same(a, b):
    return os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))


def test_G10_2_P198_the_pages_link_names_the_page_on_every_system(home):
    address, want, lane = link_of(home)
    target = read_back(address)
    faults = []
    if not same(target, want):
        faults.append(f"the link {address!r} reads back as {target!r}, not the page {want!r}")
    elif not os.path.isfile(target):
        faults.append(f"the link names {target!r}, and no page is there")
    else:
        with open(target, encoding="utf-8") as f:
            if TITLE not in f.read():
                faults.append(f"the page the link names does not hold the open ask: {target!r}")
    js = json.loads(door.run("status", "--lane", lane, "--json", stdin="{}"))["data"]
    if js.get("link") != address or not same(js.get("page", ""), want):
        faults.append(f"status --json does not name the page and the same link: {js}")
    said = door.run("page")
    if address not in said:
        faults.append(f"pitboard page does not give the same address: {address!r} not in {said!r}")
    assert not faults, "\n".join(faults)


@pytest.mark.skipif(os.name == "nt", reason="on Windows a name before the path names another computer's share, so the "
                                            "link there carries no name")
def test_G10_2_P198_off_windows_the_link_keeps_the_computers_name_and_still_names_the_page(home, monkeypatch):
    monkeypatch.setattr(socket, "gethostname", lambda: "build-box-2")
    address, want, _ = link_of(home)
    parts = urlsplit(address)
    assert parts.netloc == "build-box-2", f"the link does not carry the computer's name: {address!r}"
    assert same(read_back(address), want), f"the link {address!r} does not name the page {want!r}"
