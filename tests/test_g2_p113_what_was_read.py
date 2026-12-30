"""P113 (G2): the line on Pit Board's own entries says what was read.

Seen 2026-11-25 in a stock Linux guest coming from 0.1.2: `pitboard version` said "Pit Board's own, open to other
accounts: 3" for two folders of mode 775 and a file of mode 664 whose group had one member, the owner. The count read
the mode alone. It now names other accounts only where another account can really write (the group has another
member, or everyone may write, and every folder above lets that account in); the rest are counted as what their mode
says. Setup's closing step takes the write bits off either way.
"""
import io
import os
import shutil
import stat
import tempfile

import pytest

from claude_list import listed_for_the_account, taken_off_by_claude_code
from conftest import NOT_ON_WINDOWS_MODE, SHORT_TMP

from pitboard import cli, setup as S

REALLY = "Pit Board's own, open to other accounts"
BY_MODE = "Pit Board's own, group or everyone may write by mode"


@pytest.fixture
def place(monkeypatch):
    """A short folder under /tmp that any account can pass (pytest's own folder lets nobody else in), with a home
    folder and a Pit Board home that setup made, then left as an older version left them under umask 002."""
    d = tempfile.mkdtemp(prefix="pb", dir=SHORT_TMP)
    os.chmod(d, 0o755)
    home, pb = os.path.join(d, "home"), os.path.join(d, "pb")
    os.makedirs(os.path.join(home, ".claude"))
    for p in (home, os.path.join(home, ".claude")):
        os.chmod(p, 0o755)
    listed_for_the_account(os.path.join(home, ".claude"))   # P63 (c): Pit Board installed, as on the README's road
    monkeypatch.setenv("HOME", home)
    monkeypatch.setenv("PITBOARD_HOME", pb)
    monkeypatch.setenv("PITBOARD_MACHINE", "studio-1")
    for k in ("PITBOARD_LANE", "CLAUDE_CODE_SESSION_ID", "NO_COLOR"):
        monkeypatch.delenv(k, raising=False)
    old = os.umask(0)
    os.umask(old | 0o022)
    try:
        assert run("setup", "--minimal", "--apply")[0] == 0
        taken_off_by_claude_code(os.path.join(home, ".claude"))   # P63 (c): then Claude Code's own uninstall took it off
        os.makedirs(os.path.join(pb, "state"), exist_ok=True)
        with open(os.path.join(pb, "state", "s1.activity"), "w") as f:
            f.write("idle 2026-11-25T00:00:00Z\n")
        yield pb
    finally:
        os.umask(old)
        shutil.rmtree(d)


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    return cli.main(list(argv), stdout=out, stderr=err), out.getvalue(), err.getvalue()


def left_by_an_older_version(pb, home_mode=0o775, file_mode=0o664):
    for rel, m in ((".", home_mode), ("bin", 0o775), ("state", 0o755), ("state/s1.activity", file_mode)):
        os.chmod(os.path.join(pb, rel), m)


def said(monkeypatch, members, groups=None):
    """What `pitboard version` and setup's plan say, with the group's other members planted."""
    monkeypatch.setattr(S, "_other_members", lambda g, owner: members)
    monkeypatch.setattr(S, "_groups", lambda uid: groups)
    code, version, err = run("version")
    assert code == 0, err
    code, plan, err = run("setup", "--minimal")
    assert code == 0, err
    own = [ln for ln in version.splitlines() if ln.startswith("Pit Board's own")]
    items = [ln.split(". ", 1)[1].split(": ", 1)[0] for ln in plan.splitlines()
             if ln[:1].isdigit() and "Pit Board's own" in ln]
    assert max(len(ln) for ln in version.splitlines()) <= 100, version
    return own, items, version, plan


@NOT_ON_WINDOWS_MODE
def test_G2_P113_the_line_names_other_accounts_only_where_another_account_can_really_write(place, monkeypatch):
    pb = place
    gid = os.stat(pb).st_gid
    faults = []                                    # every case is read, so a red run names each one that fails

    def case(name, got, want):
        if got != want:
            faults.append(f"{name}: {got}, expected {want}")

    # 1. a group of one (the ordinary Linux desktop): nobody else can write, whatever the mode says
    left_by_an_older_version(pb)
    own, items, version, plan = said(monkeypatch, set())
    case("a group of one, version", own, [f"{BY_MODE}: 3"])
    case("a group of one, plan", items, [BY_MODE])
    if "other accounts" in version or "other accounts" in plan:
        faults.append("a group of one: the words \"other accounts\" are said")
    if "  read from their group's members and the folders above: only you and root can write them" \
            not in version.splitlines():
        faults.append("a group of one: version does not say why they are not open")

    # 2. a group of two, and every folder above lets the second member in
    own, items, version, plan = said(monkeypatch, {4242}, {gid})
    case("a group of two, version", own, [f"{REALLY}: 3"])
    case("a group of two, plan", items, [REALLY])

    # 3. a closed folder above (the home at 700): the second member cannot reach what is inside
    left_by_an_older_version(pb, home_mode=0o700, file_mode=0o666)
    own, items, version, plan = said(monkeypatch, {4242}, {gid})
    case("a closed folder above, version", own, [f"{BY_MODE}: 2"])
    case("a closed folder above, plan", items, [BY_MODE])
    if "other accounts" in version or "other accounts" in plan:
        faults.append("a closed folder above: the words \"other accounts\" are said")

    # 4. the group's members could not be read: never "other accounts", and said
    left_by_an_older_version(pb)
    own, items, version, plan = said(monkeypatch, None)
    case("members not read, version", own, [f"{BY_MODE}: 3"])
    if "  who else is in their group could not be read: 3" not in version.splitlines():
        faults.append("members not read: version does not say so")
    if "other accounts" in version or "other accounts" in plan:
        faults.append("members not read: the words \"other accounts\" are said")

    # 5. an entry everyone may write, in a group of one: that one is open, the other two are not
    left_by_an_older_version(pb, file_mode=0o666)
    own, items, version, plan = said(monkeypatch, set())
    case("everyone may write one, version", own, [f"{REALLY}: 1", f"{BY_MODE}: 2"])
    case("everyone may write one, plan", items, [REALLY, BY_MODE])
    tail = version.split(f"{BY_MODE}: 2\n", 1)[-1].splitlines()[:2]
    if not (len(tail) == 2 and tail[1].startswith("  to close them: ")):
        faults.append(f"everyone may write one: no line to close them under the two counts: {tail}")
    if version.count("  to close them: ") != 1:
        faults.append("everyone may write one: the line to close them is not said once")

    # the closing step takes the write bits off either way
    home = os.environ["HOME"]
    listed_for_the_account(os.path.join(home, ".claude"))      # P63 (c): Pit Board installed again, then setup
    code, out, err = run("setup", "--minimal", "--apply")
    taken_off_by_claude_code(os.path.join(home, ".claude"))    # P63 (c): then Claude Code's own uninstall took it off
    left = [os.path.relpath(p, pb) for p in [pb] + [os.path.join(t, n) for t, ds, fs in os.walk(pb) for n in ds + fs]
            if not os.path.islink(p) and stat.S_IMODE(os.lstat(p).st_mode) & 0o022]
    if code != 0 or left or out.count("closed: group and other write taken off") != 2:
        faults.append(f"the closing step: exit {code}, still writable {left}\n{out}{err}")
    own, items, version, plan = said(monkeypatch, set())
    case("after closing, version", own, [])
    case("after closing, plan", items, [])
    assert not faults, "\n".join(faults)
