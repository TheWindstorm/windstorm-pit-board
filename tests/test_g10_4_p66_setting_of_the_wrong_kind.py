"""P66 (G10.4), the second layer: a setting of the wrong kind in config.json is not used, and that is said.

Seen 2026-11-24 and again 2026-11-26 in made homes: `"escalate_after_hours": "abc"` or `null` in config.json, as a
hand edit could leave, and the status line printed nothing with an ask open, while the board ended with
"unexpected error: TypeError". No version changed a setting's kind.

What holds now: a value of another kind than its setting's is left out, as a config file that cannot be read is
(the defaults are in use, so an ask is never lost to a config fault); the status line and the board show the asks;
`version` says which setting, what kind it wants and that its default is in use. A value of the right kind is used as
before, and so is `null` for a setting whose default is "not set".
"""
import io
import json

import pytest

from conftest import NEEDS_ZONE_LIST
from pitboard import cli, lane as L, store as s

SID = "00000000-0000-4000-8000-000000000211"
KEY = "api-server"
ASKS = "🔴 RED 2 asks (word) · oldest under 1 min · type pb"
NUMBER, WHOLE, YESNO, TEXT = "a number", "a whole number", "true or false", "text"
KINDS = {"machine": TEXT, "operator_name": TEXT, "display_tz": TEXT, "hub_url": TEXT, "wake": TEXT,
         "escalate_after_hours": NUMBER, "urgent_deadline_hours": NUMBER, "update_check_hours": NUMBER,
         "reminder_max_items": WHOLE, "stop_catch": YESNO, "self_update": YESNO}
WRONG = {NUMBER: ["abc", None, [24], True, {}], WHOLE: [1.5, "20", None, False], YESNO: ["yes", 1, 0, None, []],
         TEXT: [7, ["Europe/Berlin"], True, {}]}
RIGHT = {"machine": "studio-9", "operator_name": "Sam", "display_tz": "Europe/Berlin", "hub_url": "https://hub.example",
         "wake": "tmux", "escalate_after_hours": 1.5, "urgent_deadline_hours": 2, "update_check_hours": 0.5,
         "reminder_max_items": 3, "stop_catch": False, "self_update": False}


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    pb = tmp_path / "home" / ".pitboard"
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("PITBOARD_HOME", str(pb))
    monkeypatch.setenv("NO_COLOR", "1")
    for k in ("PITBOARD_LANE", "CLAUDE_CODE_SESSION_ID", "TMUX_PANE", "COLUMNS", "PITBOARD_HUB_URL", "PITBOARD_TZ",
              "PITBOARD_MACHINE", "PITBOARD_SELF_UPDATE", "PITBOARD_WRAPPER_SID", "PITBOARD_WRAPPER_NAME"):
        monkeypatch.delenv(k, raising=False)
    return pb


def run(*argv, stdin=""):
    out, err = io.StringIO(), io.StringIO()
    real = cli.sys.stdin
    cli.sys.stdin = io.StringIO(stdin)
    try:
        code = cli.main(list(argv), stdout=out, stderr=err)
    finally:
        cli.sys.stdin = real
    return code, out.getvalue(), err.getvalue()


def world(home):
    L.resolve(SID, "API Server")
    for title in ("Merge now?", "Ship it?"):
        assert run("add", "--lane", KEY, "--title", title, "--suggested", "yes")[0] == 0


def config(home, **values):
    (home / "config.json").write_text(json.dumps(values))


def test_G10_4_P66_every_setting_has_a_kind():
    assert set(KINDS) == set(s.DEFAULTS), "a setting was added or taken away: give it a kind here and in the store"


@pytest.mark.parametrize("key", sorted(KINDS))
def test_G10_4_P66_a_setting_of_the_wrong_kind_is_not_used_and_version_says_so(home, monkeypatch, key):
    world(home)
    default = s.config()[key]
    faults = []
    for value in WRONG[KINDS[key]]:
        if value is None and s.DEFAULTS[key] is None:
            continue                                  # null is "not set" for these
        config(home, **{key: value})
        tried = f"{key} = {json.dumps(value)}"
        try:
            got = s.config()[key]
        except Exception as e:  # noqa: BLE001
            got = f"{type(e).__name__}"
        if got != default or type(got) is not type(default):
            faults.append(f"{tried}: the setting in use is {got!r}, not its default {default!r}")
        line = run("status", stdin=json.dumps({"session_id": SID}))
        if line != (0, ASKS, ""):
            faults.append(f"{tried}: the status line: {line!r}")
        monkeypatch.setenv("PITBOARD_LANE", KEY)
        code, out, err = run("board", "--plain")
        monkeypatch.delenv("PITBOARD_LANE")
        if code != 0 or "· 2 open ·" not in out or err:
            faults.append(f"{tried}: the board: exit {code}, {out[:60]!r}, {err[:120]!r}")
        code, out, err = run("version")
        want = f"config file: {key} is not {KINDS[key]}; its default is in use"
        if code != 0 or want not in out.splitlines():
            faults.append(f"{tried}: version does not say {want!r}")
    assert not faults, f"{len(faults)} fault(s): " + "; ".join(faults)


def test_G10_4_P66_control_a_setting_of_the_right_kind_is_used_and_nothing_is_said(home):
    world(home)
    config(home, **RIGHT)
    cfg = s.config()
    assert {k: cfg[k] for k in RIGHT} == RIGHT
    code, out, err = run("version")
    assert code == 0 and not [ln for ln in out.splitlines() if ln.startswith("config file:")], out
    config(home, machine=None, display_tz=None, hub_url=None, escalate_after_hours=48, not_a_setting=["kept out"])
    cfg = s.config()
    assert (cfg["display_tz"], cfg["hub_url"], cfg["escalate_after_hours"]) == (None, None, 48)
    assert "not_a_setting" not in cfg and "config file:" not in run("version")[1]


def test_G10_4_P66_a_key_that_is_no_setting_is_never_named_and_hides_no_setting(home):
    world(home)
    config(home, not_a_setting="x", wake=7, escalate_after_hours="abc", operator_name="Sam")
    code, out, err = run("version")
    said = [ln for ln in out.splitlines() if ln.startswith("config file:")]
    assert code == 0 and said == ["config file: escalate_after_hours is not a number; its default is in use",
                                  "config file: wake is not text; its default is in use"], (code, out, err)
    assert s.config()["operator_name"] == "Sam"       # the setting of the right kind beside them is in use


def test_G10_4_P66_the_two_values_seen_show_the_ask(home, monkeypatch):
    """As seen: one can-wait ask open, `"escalate_after_hours": "abc"`, then null."""
    L.resolve(SID, "API Server")
    assert run("add", "--lane", KEY, "--title", "Later?", "--suggested", "yes", "--severity", "can-wait")[0] == 0
    faults = []
    for value in ("abc", None):
        config(home, escalate_after_hours=value, display_tz="Europe/Berlin")
        code, out, err = run("status", stdin=json.dumps({"session_id": SID}))
        if (code, err) != (0, "") or "1 ask (word)" not in out:
            faults.append(f"{value!r}: the status line: {(code, out, err)!r}")
        d = json.loads(run("status", "--json", stdin=json.dumps({"session_id": SID}))[1] or "{}")
        if (d.get("ok"), d.get("ids")) != (True, ["A1"]):
            faults.append(f"{value!r}: status --json: {d!r}")
        monkeypatch.setenv("PITBOARD_LANE", KEY)
        code, out, err = run("board", "--plain")
        monkeypatch.delenv("PITBOARD_LANE")
        if code != 0 or "· 1 open ·" not in out:
            faults.append(f"{value!r}: the board: exit {code}, {out[:70]!r}, {err[:100]!r}")
    assert not faults, f"{len(faults)} fault(s): " + "; ".join(faults)


@NEEDS_ZONE_LIST
def test_G10_4_P66_the_two_values_seen_show_the_ask_zone(home, monkeypatch):
    """The zone half of the test above: display_tz, the setting of the right kind beside them, is in use."""
    L.resolve(SID, "API Server")
    monkeypatch.setenv("PITBOARD_LANE", KEY)
    for value in ("abc", None):
        config(home, escalate_after_hours=value, display_tz="Europe/Berlin")
        code, out, err = run("board", "--plain")
        assert code == 0 and "CE" in out.splitlines()[0], (value, out[:70], err[:100])
