"""P38 (the maintainer's ruling): every setting Pit Board reads is named where a person reads it. Each environment
read in the code is in one of three groups: the README's list of settings a person may set, the facts Claude Code
and the terminal give, or the launcher's and the status line wrapper's own markers to the code they start,
which they set themselves."""
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOST = {"CLAUDE_CODE_SESSION_ID", "CLAUDE_ENV_FILE", "CLAUDE_PLUGIN_ROOT", "TMUX_PANE", "NO_COLOR", "COLUMNS", "TZ",
        "TERM_PROGRAM", "KITTY_WINDOW_ID",       # P88: the terminal's own name for itself, read for setup's plan only
        "CLAUDE_CONFIG_DIR",                     # P80: Claude Code's config folder, where its list of running sessions is
        "CLAUDE_CODE_GIT_BASH_PATH",             # W-SEGMENT: Claude Code's own setting for the Git Bash it runs commands in
        "CLAUDE_CODE_POWERSHELL_RESPECT_EXECUTION_POLICY",   # W-SEGMENT: Claude Code's own, kept for PowerShell's Bypass
        "SYSTEMROOT",                            # W-SEGMENT: Windows' own folder, where Windows PowerShell 5.1 is
        "PATH", "PATHEXT",                       # P340: where the alarm finds the two programs it is told to start
        "WINDSTORM_HOME",                        # P340: the alarm's folder for the family's tests, no setting of a person
        "CLAUDE_CODE_ENTRYPOINT", "CLAUDE_CODE_SESSION_ATTENDED",   # P201: Claude Code's facts of a session with no
        "CLAUDE_PID"}                                               # person in it, read by the hooks
OWN = {"PITBOARD_LAUNCH_STEP", "PITBOARD_LAUNCH_UNREAD", "PITBOARD_LAUNCH_NS",   # the launcher's, to its own code
       "PITBOARD_LAUNCH_HOME",                           # P134: the launcher's mark on a home it named for the call
       "PITBOARD_WRAPPER_SID", "PITBOARD_WRAPPER_NAME",                          # P54: the wrapper's, to status
       "PITBOARD_WORDS_WHOLE"}            # P295 (c): the sh launcher's, to its own code: the words came as typed
HANDED = {"MSYSTEM",               # P369: Git Bash's own, read only in what the launcher was handed
          "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC"}   # P348: Claude Code's own, read only in what the launcher was
#                                 handed (leave.person_env) and in a settings file; never kept in launch.NAMES
TAKEN_OUT = {"PITBOARD_POWERSHELL_WORDS",   # P303: the words typed in PowerShell, taken out by from_powershell.py
             "PITBOARD_BOOT"}   # P129: the sh launcher's code, to its own Python, which takes it out before launch.py runs;
#                                 never kept (launch.NAMES), so no inherited one reaches a child
READ = re.compile(r"""(?:environ(?:\.get)?|env\.get|getenv)\s*[\[(]\s*["']([A-Z][A-Z0-9_]*)["']""")
TOKEN = re.compile(r"""["']((?:PITBOARD|CLAUDE)_[A-Z0-9_]+)["']""")      # quoted: a name, not a constant
SHELL = re.compile(r"\$\{?((?:PITBOARD|CLAUDE)_[A-Z0-9_]+)")
IN_ENV = re.compile(r"""["']([A-Z][A-Z0-9_]*)["']\s+(?:not\s+)?in\s+(?:os\.)?(?:environ|env)\b""")


def _text(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as f:
        return f.read()


def code_reads(texts):
    """Every name the code reads from the environment, and every PITBOARD_/CLAUDE_ name it writes as a string (a
    read through a table, such as the config overrides, is found by its name; a Python constant is not a name)."""
    names = set()
    for t in texts:
        names |= set(READ.findall(t)) | set(TOKEN.findall(t)) | set(SHELL.findall(t)) | set(IN_ENV.findall(t))
    return names


def readme_settings(readme):
    part = readme.split("## Settings\n", 1)[1].split("\n## ", 1)[0]
    return set(re.findall(r"^- `([A-Z][A-Z0-9_]*)`:", part, re.M))


def problems(texts, readme):
    listed = readme_settings(readme)
    return sorted(n for n in code_reads(texts) if n not in listed | HOST | OWN | HANDED | TAKEN_OUT)


def _code():
    pkg = os.path.join(ROOT, "pitboard")
    return ([_text("pitboard", n) for n in sorted(os.listdir(pkg)) if n.endswith(".py")]
            + [_text("bin", "pitboard"), _text("hooks", "hooks.json")])


def test_G2_10_every_setting_the_code_reads_is_named_for_a_person():
    readme = _text("README.md")
    assert readme_settings(readme) == {"PITBOARD_HOME", "PITBOARD_MACHINE", "PITBOARD_TZ", "PITBOARD_SELF_UPDATE",
                                       "PITBOARD_LANE"}
    assert problems(_code(), readme) == []
    assert "PITBOARD_HUB_URL" not in code_reads(_code())                    # no hub, so no hub setting


def test_G2_10_a_read_in_no_group_fails():
    readme = _text("README.md")
    for extra in ['os.environ.get("PITBOARD_FAST_WAITS")', 'x = os.environ["SHORT_LOCKS"]',
                  'ENV = {"PITBOARD_HUB_URL": "hub_url"}', 'R="${PITBOARD_FAKE_NOW}"', 'if "SKIP_CHECKS" in env:']:
        assert problems(_code() + [extra], readme), extra
    assert problems(_code(), readme.replace("- `PITBOARD_LANE`:", "- PITBOARD_LANE:")) == ["PITBOARD_LANE"]
