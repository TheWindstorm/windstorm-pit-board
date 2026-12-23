"""P371 (G10.5, Windows): setup knows its own status line setting when the file it names is gone, and never keeps a line
it cannot tell as the person's own.

Read 2026-12-23. In an account whose home path holds a space, the setting names statusline.cmd by Windows' short form
(C:/Users/you~1/...). Windows gives the long form only of a path that is there. With statusline.cmd gone, or all of
~/.pitboard (deleted by hand, by an antivirus, or by the README's step back), setup took that line for another's: it
wrote it into statusline.py as the person's own status line, so the status line would start itself, again and again.
version said "not the wrapper any more", and uninstall said nothing of it.

On Windows this reads Windows' own short names. Elsewhere they are stood in: MYHOME~1 is My Home and PITBOA~1 is
.pitboard, a long form is given for what is there and for nothing else. The status line itself is never run here: what
setup would keep is read in the text it plans."""
import json
import ntpath
import os
import shutil
import sys

import pytest

from pitboard import leave as L
from pitboard import setup as S

SHORT = {"My Home": "MYHOME~1", ".pitboard": "PITBOA~1", ".pitbull": "PITBUL~1"}
ON_WINDOWS = os.name == "nt"


@pytest.fixture
def world(tmp_path, monkeypatch):
    user = tmp_path / "My Home"
    (user / ".claude").mkdir(parents=True)
    for k in ("HOME", "USERPROFILE"):
        monkeypatch.setenv(k, str(user))
    for k in ("PITBOARD_HOME", "CLAUDE_CONFIG_DIR", "PITBOARD_LANE", "CLAUDE_CODE_SESSION_ID"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(S, "python_on_path", lambda: ("yes", "python on the PATH"))
    monkeypatch.setattr(S, "py_runs", lambda: False)
    monkeypatch.setattr(S, "ask_folder", lambda *a: None)
    for name in ("update_items", "closing_items"):
        monkeypatch.setattr(S, name, lambda *a: [])
    monkeypatch.setattr(S, "link_item", lambda *a: S.Item("link", "", ""))
    if not ON_WINDOWS:
        def long_there(p):
            q = p.replace("\\", "/")
            for name, short in SHORT.items():
                q = q.replace(short, name)
            return q if os.path.exists(q) else None

        def short_path(p):
            q = p.replace("\\", "/")
            for name, short in SHORT.items():
                q = q.replace(name, short)
            return q if os.path.exists(p) else None
        monkeypatch.setattr(S, "CMD_RUNS", True)
        monkeypatch.setattr(S, "short_path", short_path)
        monkeypatch.setattr(L, "_long_there", long_there, raising=False)
        monkeypatch.setattr(sys, "platform", "win32")
    home = user / ".pitboard"
    home.mkdir()
    yield user, home


def _plan(home):
    return {i.name: i for i in S.plan_minimal(home=str(home))}


def _kept_as_theirs(items):
    """The command the planned statusline.py holds as the person's own, or None."""
    text = items["status line wrapper"].content.decode()
    return json.loads(next(ln for ln in text.splitlines() if ln.startswith(S.MARK))[len(S.MARK):]) or None


def _written(user, home):
    """Setup's own setting, as it writes it here, put into the settings file; its files are in the home."""
    items = _plan(home)
    line = items["status line setting"].json_obj["statusLine"]["command"]
    if "~" not in line:
        pytest.skip("this drive gives no short names (8.3): setup names the home in another way there")
    (user / ".claude" / "settings.json").write_text(json.dumps({"statusLine": {"type": "command", "command": line}}))
    for n in (L.WRAPPER_CMD, "statusline.py"):
        (home / n).write_bytes(items["status line speaker" if n == L.WRAPPER_CMD else "status line wrapper"].content)
    print("the setting:", line)
    assert L.setting_kind(line, S.wrapper_path(str(home))) == "ours"
    return line


@pytest.mark.parametrize("gone", ["the .cmd", "the whole home"])
def test_G10_5_P371_setup_knows_its_own_line_when_what_it_names_is_gone(world, gone):
    user, home = world
    line = _written(user, home)
    if gone == "the .cmd":
        (home / L.WRAPPER_CMD).unlink()
    else:
        shutil.rmtree(home)
    assert L.setting_kind(line, S.wrapper_path(str(home))) == "ours", line
    assert L.reads_as(line, S.wrapper_path(str(home))) is True, line
    assert _kept_as_theirs(_plan(home)) is None


@pytest.mark.parametrize("gone", ["the .cmd", "the whole home"])
def test_G10_5_P371_version_says_that_the_file_the_setting_names_is_not_there(world, gone):
    """Never silent about a status line setting that starts nothing: said, with the line that writes the file anew."""
    from pitboard import cli
    user, home = world
    _written(user, home)
    assert cli._setting_lines(str(home)) == []
    (home / L.WRAPPER_CMD).unlink() if gone == "the .cmd" else shutil.rmtree(home)
    said = cli._setting_lines(str(home))
    assert said[0] == "status line setting: the statusline.cmd it names is not there, so nothing of it runs", said
    assert said[1] == "  to write it anew:" and "setup --minimal --apply" in " ".join(said[2:]), said


def _written_with_python(user, home):
    """Setup's other Windows line, for a path no short name makes bare (an account named O'Brien, or a drive that gives
    none): it names Python and statusline.py, and there is no statusline.cmd at all."""
    line = 'C:/py/python.exe -I "%s"' % S.wrapper_path(str(home)).replace("\\", "/")
    (user / ".claude" / "settings.json").write_text(json.dumps({"statusLine": {"type": "command", "command": line}}))
    (home / "statusline.py").write_bytes(_plan(home)["status line wrapper"].content)
    assert L.setting_kind(line, S.wrapper_path(str(home))) == "ours"
    return line


def test_G10_5_P371_version_never_misses_a_statusline_cmd_that_the_setting_does_not_name(world):
    """Red on a Windows 11 laptop, 2026-12-23, for a home whose path holds ' or %: the status line ran, and version
    said that the statusline.cmd it names is not there, "so nothing of it runs"."""
    from pitboard import cli
    user, home = world
    _written_with_python(user, home)
    assert not (home / L.WRAPPER_CMD).exists() and cli._setting_lines(str(home)) == []


@pytest.mark.parametrize("cmd_there", [False, True])
@pytest.mark.parametrize("gone", ["the .py", "the whole home"])
def test_G10_5_P371_version_names_the_statusline_py_that_is_gone_where_the_setting_names_it(world, gone, cmd_there):
    from pitboard import cli
    user, home = world
    _written_with_python(user, home)
    if cmd_there:
        (home / L.WRAPPER_CMD).write_text("rem")
    (home / "statusline.py").unlink() if gone == "the .py" else shutil.rmtree(home)
    said = cli._setting_lines(str(home))
    assert said[0] == "status line setting: the statusline.py it names is not there, so nothing of it runs", said
    assert said[1] == "  to write it anew:" and "setup --minimal --apply" in " ".join(said[2:]), said


def test_G10_5_P371_the_short_folder_of_a_home_that_is_gone_is_known_in_its_own_place_only(world):
    """The whole home gone: its short name counts in the person's own folder alone, for that name alone, and for the
    file statusline.cmd alone."""
    user, home = world
    line = _written(user, home)
    shutil.rmtree(home)
    top = line.rsplit("/", 2)[0]
    wpath = S.wrapper_path(str(home))
    for ours in (f"{top}/PITBOA~1/statusline.cmd", f"{top}/pitboa~2/STATUSLINE.CMD", f"{top}/.pitboard/statusline.cmd"):
        assert L.setting_kind(ours, wpath) == "ours", ours
    for other in (f"{top}/PITBUL~1/statusline.cmd", f"{top}/PITBO~1/statusline.cmd", f"{top}/PI3F2A~1/statusline.cmd",
                  f"{top}/PITBOA~1.X/statusline.cmd", f"{top}/x/PITBOA~1/statusline.cmd",
                  f"{top}/.claude/PITBOA~1/statusline.cmd"):
        assert L.setting_kind(other, wpath) == "unsure", other
    assert L.setting_kind(f"{top}/PITBOA~1/mine.cmd", wpath) == "other"


def test_G10_5_P371_the_persons_own_line_in_a_folder_with_a_like_name_stays_theirs(world):
    user, home = world
    _written(user, home)
    like = user / ".pitbull"
    like.mkdir()
    (like / L.WRAPPER_CMD).write_text("@echo mine\r\n")
    (user / L.WRAPPER_CMD).write_text("@echo mine\r\n")
    short = S.short_path(str(like / L.WRAPPER_CMD)).replace("\\", "/")
    shutil.rmtree(home)
    for theirs in (short, str(like / L.WRAPPER_CMD).replace("\\", "/").join('""'), f'"{short}" --wide',
                   "~/statusline.cmd"):
        assert L.setting_kind(theirs, S.wrapper_path(str(home))) == "other", theirs
        (user / ".claude" / "settings.json").write_text(
            json.dumps({"statusLine": {"type": "command", "command": theirs}}))
        assert _kept_as_theirs(_plan(home)) == theirs


def test_G10_5_P371_a_wrapper_that_0_1_6_left_with_pit_boards_own_line_is_put_right(world):
    """The harm done already, under 0.1.6: statusline.py holds Pit Board's own line as the person's, and setup's record
    holds a settings file from before setup that names it. Setup run once more keeps neither, and says that the
    person's own line is not shown; uninstall puts neither back."""
    user, home = world
    line = _written(user, home)
    wpath, st = S.wrapper_path(str(home)), user / ".claude" / "settings.json"
    with open(wpath, "wb") as f:
        f.write(S.windows_wrapper_text(line, str(home)).encode("utf-8"))
    items = _plan(home)
    assert _kept_as_theirs(items) is None and "is not shown after this" in items["status line wrapper"].action
    raw = st.read_bytes()
    entry = {"path": str(st), "before": raw.decode(), "after_sha256": L.sha256(raw)}
    for e in (entry, None):
        census, plan = L.Census(False), {}
        assert L.settings_back(str(st), str(home), e, census, False, plan) is True
        assert json.loads(plan[str(st)]) == {}, census.rows
        assert "holds Pit Board's own line in its place" in census.rows[0][2], census.rows


# A statusline.cmd that is the person's by its folder's name alone, wherever that folder is: on a drive that is away,
# behind a variable, or beside the folder a session starts in.
THEIRS = ["D:/tools/statusline.cmd", "%APPDATA%\\mytool\\statusline.cmd", '"$env:LOCALAPPDATA/x/statusline.cmd"',
          "$CLAUDE_CONFIG_DIR/statusline.cmd", "scripts/statusline.cmd"]


@pytest.mark.parametrize("theirs", THEIRS)
def test_G10_5_P371_a_persons_own_statusline_cmd_is_kept_by_every_setup_and_put_back(world, theirs):
    """Only a folder that has the name of Pit Board's own, or a short name, can be Pit Board's. Any other line is the
    person's: kept by setup, by the second setup, and put back by uninstall, from its record and from the wrapper."""
    user, home = world
    st, wpath = user / ".claude" / "settings.json", S.wrapper_path(str(home))
    st.write_text(json.dumps({"statusLine": {"type": "command", "command": theirs}, "model": "x"}, indent=3))
    before = st.read_bytes()
    assert L.setting_kind(theirs, wpath) == "other"
    for _ in ("setup", "setup a second time"):
        items = _plan(home)
        assert _kept_as_theirs(items) == theirs
        if "status line speaker" in items and items["status line speaker"].content:
            (home / L.WRAPPER_CMD).write_bytes(items["status line speaker"].content)
        if items["status line wrapper"].content:
            (home / "statusline.py").write_bytes(items["status line wrapper"].content)
        if items["status line setting"].json_obj:
            st.write_text(json.dumps(items["status line setting"].json_obj, indent=2))
    raw = st.read_bytes()
    assert theirs not in json.loads(raw)["statusLine"]["command"]
    plan = {}
    entry = {"path": str(st), "before": before.decode(), "after_sha256": L.sha256(raw)}
    assert L.settings_back(str(st), str(home), entry, L.Census(False), False, plan) is True and plan[str(st)] == before
    census, plan = L.Census(False), {}
    assert L.settings_back(str(st), str(home), None, census, False, plan) is True
    assert json.loads(plan[str(st)]) == json.loads(before), census.rows


@pytest.mark.parametrize("held, kind", [("{}/old/.pitboard/statusline.cmd", "unsure"),
                                        ('"{}/.pitboard/statusline.py', "unread")])
def test_G10_5_P371_what_the_wrapper_keeps_and_cannot_be_told_is_never_dropped(world, held, kind):
    """statusline.py holds, as the person's, a line that cannot be told or cannot be read: never called Pit Board's
    own. The first stops setup with the one step, the second stays kept; uninstall puts either back."""
    user, home = world
    _written(user, home)
    held = held.format(str(user).replace("\\", "/"))
    st, wpath = user / ".claude" / "settings.json", S.wrapper_path(str(home))
    assert L.setting_kind(held, wpath) == kind
    with open(wpath, "wb") as f:
        f.write(S.windows_wrapper_text(held, str(home)).encode("utf-8"))
    if kind == "unsure":
        with pytest.raises(S.Stop) as e:
            _plan(home)
        said, (tell,) = str(e.value), e.value.tell
        assert "in a folder Pit Board does not find" in said and "Nothing changed." in said and "old" in said, said
        assert "Put that folder back if the status line is your own" in tell and "settings.json" in tell, tell
    else:
        assert _kept_as_theirs(_plan(home)) == held
    census, plan = L.Census(False), {}
    assert L.settings_back(str(st), str(home), None, census, False, plan) is True
    assert json.loads(plan[str(st)])["statusLine"]["command"] == held, census.rows
    assert "Pit Board's own line" not in str(census.rows)


@pytest.mark.parametrize("line", ["{}/PI3F2A~1/statusline.cmd", '"{}/a b/.pitboard/statusline.cmd" x',
                                  "~/old/.PitBoard/statusline.cmd", "$HOME/old/PITBOA~3/statusline.cmd",
                                  "%APPDATA%\\.pitboard\\statusline.cmd", "cmd /c '{}/old/.pitboard/StatusLine.CMD'"])
def test_G10_5_P371_a_line_that_cannot_be_told_stops_setup_and_is_named_by_version_and_uninstall(world, line):
    """"Could not tell" is never "theirs": setup changes nothing, names the line's path and gives one step."""
    user, home = world
    line = line.format(str(user).replace("\\", "/"))
    st = user / ".claude" / "settings.json"
    st.write_text(json.dumps({"statusLine": {"type": "command", "command": line}}))
    before = st.read_bytes()
    with pytest.raises(S.Stop) as e:
        _plan(home)
    said, (tell,) = str(e.value), e.value.tell
    assert "names a statusline.cmd in a folder Pit Board does not find" in said and "Nothing changed." in said, said
    assert any(x in said for x in ("old", "PI3F2A~1", "a b", "APPDATA")), said
    assert tell.endswith("Put that folder back if the status line is your own, or take the statusLine entry out of "
                         "that file if it is not, then run setup once more."), tell
    from pitboard import cli
    said = " ".join(cli._setting_lines(str(home)))
    assert "in a folder Pit Board does not find, so whose it is cannot be told" in said, said
    census = L.Census(False)
    assert L.settings_back(str(st), str(home), None, census, False, {}) is True
    assert len(census.rows) == 1 and "whose it is cannot be told: left as it is" in census.rows[0][2], census.rows
    assert st.read_bytes() == before


def test_G10_5_P371_P20_a_statusline_cmd_in_a_folder_that_is_gone_ends_with_one_block(world):
    """The whole of what the command prints, read as every other stop's block; then its step, done: setup goes on."""
    import io

    from pitboard import cli
    from test_g6_3_p20_one_block import block_faults
    user, home = world
    st = user / ".claude" / "settings.json"
    st.write_text(json.dumps({"statusLine": {"type": "command", "command": "~/old/.pitboard/statusline.cmd"}}))
    before = st.read_bytes()
    out, err = io.StringIO(), io.StringIO()
    code = cli.main(["setup", "--minimal", "--apply"], stdout=out, stderr=err)
    err = err.getvalue()
    faults = ([f"exit {code}"] if code != 6 else []) + block_faults(err)
    faults += [] if st.read_bytes() == before and not list(home.iterdir()) else ["something was changed"]
    st.write_text("{}")                                       # the step: the entry taken out of that file
    faults += [] if "status line setting" in _plan(home) else ["setup does not go on after the step"]
    assert not faults, "\n".join(faults) + "\n" + err


@pytest.mark.skipif(not ON_WINDOWS, reason="Windows' own short names, from setup to uninstall")
@pytest.mark.parametrize("gone", ["the .cmd", "the whole home"])
def test_G10_5_P371_on_windows_setup_version_and_uninstall_after_the_file_is_gone(tmp_path, monkeypatch, capsys, gone):
    """The commands themselves. The status line is never run: what setup kept as the person's own is read in
    statusline.py. The setting's line is printed for both worlds, in a green run too."""
    import io

    from claude_list import listed_for_the_account
    from conftest import NO_CLAUDE_PATH
    from pitboard import cli
    user = tmp_path / "My Home"
    (user / ".claude").mkdir(parents=True)
    listed_for_the_account(user / ".claude")
    for k in ("HOME", "USERPROFILE"):
        monkeypatch.setenv(k, str(user))
    monkeypatch.delenv("PITBOARD_HOME", raising=False)
    monkeypatch.setenv("PATH", NO_CLAUDE_PATH)
    st, home = user / ".claude" / "settings.json", user / ".pitboard"
    st.write_text(json.dumps({"statusLine": {"type": "command", "command": "echo mine"}, "model": "x"}, indent=2))

    def run(*argv):
        out, err = io.StringIO(), io.StringIO()
        return cli.main(list(argv), stdout=out, stderr=err), out.getvalue() + err.getvalue()

    def kept():
        text = (home / "statusline.py").read_text(encoding="utf-8")
        return json.loads(next(ln for ln in text.splitlines() if ln.startswith(S.MARK))[len(S.MARK):])
    code, said = run("setup", "--minimal", "--apply")
    assert code == 0, said
    line = json.loads(st.read_text())["statusLine"]["command"]
    with capsys.disabled():
        print(f"\n{gone}: the setting: {line}")
    if ntpath.basename(line).lower() != "statusline.cmd" or "~" not in line:
        pytest.skip("this drive gives no short names (8.3)")
    (home / L.WRAPPER_CMD).unlink() if gone == "the .cmd" else shutil.rmtree(home)
    if gone == "the .cmd":
        said = run("version")[1]
        assert "not the wrapper any more" not in said and "the statusline.cmd it names is not there" in said, said
    code, said = run("setup", "--minimal", "--apply")
    assert code == 0, said
    with capsys.disabled():
        print(f"{gone}: kept as the person's own: {kept()}")
    assert kept() == ("echo mine" if gone == "the .cmd" else None), said
    assert (home / L.WRAPPER_CMD).is_file()
    code, said = run("uninstall", "--apply")
    left = json.loads(st.read_text()).get("statusLine")
    assert "statusline.cmd" not in json.dumps(left or ""), said
    if gone == "the .cmd":
        assert left == {"type": "command", "command": "echo mine"}, said


@pytest.mark.skipif(not ON_WINDOWS, reason="the commands themselves, on Windows")
@pytest.mark.parametrize("theirs", THEIRS)
def test_G10_5_P371_on_windows_a_persons_own_statusline_cmd_comes_through_every_command(tmp_path, monkeypatch, theirs):
    import io

    from claude_list import listed_for_the_account
    from conftest import NO_CLAUDE_PATH
    from pitboard import cli
    user = tmp_path / "My Home"
    (user / ".claude").mkdir(parents=True)
    listed_for_the_account(user / ".claude")
    for k in ("HOME", "USERPROFILE"):
        monkeypatch.setenv(k, str(user))
    for k in ("PITBOARD_HOME", "CLAUDE_CONFIG_DIR"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("PATH", NO_CLAUDE_PATH)
    st = user / ".claude" / "settings.json"
    st.write_text(json.dumps({"statusLine": {"type": "command", "command": theirs}, "model": "x"}, indent=3))
    before = st.read_bytes()
    for argv in (["setup", "--minimal", "--apply"],) * 2:
        out = io.StringIO()
        assert cli.main(argv, stdout=out, stderr=out) == 0, out.getvalue()
        text = (user / ".pitboard" / "statusline.py").read_text(encoding="utf-8")
        assert json.loads(next(ln for ln in text.splitlines() if ln.startswith(S.MARK))[len(S.MARK):]) == theirs
    out = io.StringIO()
    cli.main(["uninstall", "--apply"], stdout=out, stderr=out)
    assert st.read_bytes() == before, out.getvalue()
