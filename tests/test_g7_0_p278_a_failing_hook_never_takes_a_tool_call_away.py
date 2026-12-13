"""P278 (G7.0): Pit Board's hook before CronCreate and ScheduleWakeup never takes the call away when it fails.

Seen 2026-12-13 on a stock Windows 11 virtual machine with no Git for Windows (Claude Code 2.1.346, a stand-in for the
model): Claude Code gave Pit Board 0.1.5's hook lines to PowerShell, each failed, and the one before CronCreate stopped
that call ("blocking because Git Bash wasn't found"). In the same run a hook line with onFailure "continue" failed the
same way and CronCreate ran. Claude Code's hooks documentation names the events where a failing hook can block on
Windows: PreToolUse, PermissionRequest and PreSkillShellCommand. Seen the same day on Linux: Claude Code 2.1.280, the
oldest the README names, loads a hooks.json with the key and runs all its hooks, from a folder and from a catalog.
Seen the same day on Linux with 2.1.280 and 2.1.346 (a plugin from a local catalog, updated while a session ran): the
open session ran its old hook list until `/reload-plugins` was typed in it, and the new one after. On Windows without
Git Bash no hook of Pit Board's runs to say so: the README says it.

This test reads hooks/hooks.json: every hook of Pit Board's on one of those events has onFailure "continue", and no
other hook has the key. It reads the README's install paragraph for the setting, the version that reads it, and why
the prompt hook has none; and the README's step for every session open across an update, on every system.
"""
import json
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CAN_BLOCK = ("PreToolUse", "PermissionRequest", "PreSkillShellCommand")


def hooks():
    with open(os.path.join(ROOT, "hooks", "hooks.json"), encoding="utf-8") as f:
        data = json.load(f)
    return [(event, h) for event, groups in data["hooks"].items() for g in groups for h in g["hooks"]]


def install_paragraph():
    with open(os.path.join(ROOT, "README.md"), encoding="utf-8") as f:
        text = f.read()
    i = text.index("It needs Python 3.9 or newer")
    j = text.find("\n\n", i)
    return text[i:j if j >= 0 else len(text)]


def test_G7_0_P278_a_failing_hook_never_takes_a_tool_call_away():
    faults = []
    all_hooks = hooks()
    if not any(event in CAN_BLOCK for event, _ in all_hooks):
        faults.append("hooks.json has no hook on " + ", ".join(CAN_BLOCK) + ": nothing here for this test to read")
    for event, h in all_hooks:
        if event in CAN_BLOCK and h.get("onFailure") != "continue":
            faults.append(f"a {event} hook has onFailure {h.get('onFailure')!r}, not 'continue': {h.get('command', '')[-60:]!r}")
        if event not in CAN_BLOCK and "onFailure" in h:
            faults.append(f"a {event} hook has onFailure, which only {', '.join(CAN_BLOCK)} take")
    sentences = re.split(r"(?<=[.:])\s+(?=[A-Z])", install_paragraph())
    if not [s for s in sentences if "`onFailure`" in s and "`continue`" in s and "2.1.295" in s]:
        faults.append("no sentence of the install paragraph names `onFailure`, `continue` and 2.1.295")
    if not [s for s in sentences if "prompt hook" in s and "does not stop the prompt" in s]:
        faults.append("the install paragraph does not say why the prompt hook has no such setting")
    if not [s for s in sentences if "was open" in s and "**To update**" in s]:
        faults.append("the install paragraph does not point a session open across the update at its step")
    with open(os.path.join(ROOT, "README.md"), encoding="utf-8") as f:
        readme = " ".join(f.read().split())
    if ("After an update, type `/reload-plugins` in each session that was open, or start it again: until then it "
            "keeps the hooks it started with (seen on Linux).") not in readme:
        faults.append("the README does not give the step for every session open across an update")
    assert not faults, "\n".join(faults)
