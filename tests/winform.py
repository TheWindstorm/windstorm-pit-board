"""P184, P216: the form of a person's step on Windows, for the tests that read one. Not a test file.

Written here on its own, from the rulings' words, never taken from the code (pitboard/leave.py builds the same text
its own way; a test that copied it would pass whatever the code says):
- a word stays bare only when no shell needs quotes for it;
- PowerShell quotes in '...', each of its five quote characters (' and U+2018 to U+201B) doubled, with & in front of a
  quoted program; Command Prompt quotes in "..."; Git Bash in '...', a ' written '\\'' (its own form, used where a word
  holds $, `, ! or a backslash that ends the word or stands before another);
- a step of more than one command is ONE line in each shell, each command after the first run only when the one
  before ended well (ruled 2026-12-06 after P158's gap): A && B && C in Command Prompt and Git Bash,
  A; if ($?) { B; if ($?) { C } } in PowerShell 5.1 and 7;
- PowerShell's line first, under "In PowerShell:"; then "In Command Prompt or Git Bash:" with the one line both take,
  or each under its own name where Git Bash needs its own form, or Git Bash alone and the sentence that Command
  Prompt gets no line where a word holds % or "; a step that is the same in every shell is said once, unlabelled.
"""
import os
import re
import sys

PS_LABEL, BOTH_LABEL = "In PowerShell:", "In Command Prompt or Git Bash:"
CMD_LABEL, BASH_LABEL = "In Command Prompt:", "In Git Bash:"
LABELS = (PS_LABEL, BOTH_LABEL, CMD_LABEL, BASH_LABEL)

_BARE_ARG = re.compile(r"[A-Za-z0-9_.:=+/-][A-Za-z0-9_.:=@+/-]*\Z")
_BARE_PROGRAM = re.compile(r"[A-Za-z0-9_.-]+\Z")
_BASH_OWN = re.compile(r"[$`!]|\\\\|\\\Z")


def bare(i, w):
    return bool((_BARE_PROGRAM if i == 0 else _BARE_ARG).match(w))


def ps(argv):
    if argv[0] in ("pushd", "cd") and len(argv) == 2:         # P292: a folder by its letters, never a pattern
        verb = "Push-Location" if argv[0] == "pushd" else "Set-Location"
        return f"{verb} -LiteralPath '" + re.sub("(['‘’‚‛])", r"\1\1", argv[1]) + "'"
    words = [w if bare(i, w) else "'" + re.sub("(['‘’‚‛])", r"\1\1", w) + "'"
             for i, w in enumerate(argv)]
    return ("& " if words[0].startswith("'") else "") + " ".join(words)


def cmd(argv):
    return " ".join(w if bare(i, w) else f'"{w}"' for i, w in enumerate(argv))


def bash(argv):
    return " ".join(w if bare(i, w) else "'" + w.replace("'", "'\\''") + "'" for i, w in enumerate(argv))


def ps_chained(lines):
    """A; if ($?) { B; if ($?) { C } }"""
    if len(lines) == 1:
        return lines[0]
    return f"{lines[0]}; if ($?) {{ {ps_chained(lines[1:])} }}"


def said(cmds, no_cmd_line=None):
    """The text of a step for these commands (argument lists), as the rule above says it. no_cmd_line: the sentence
    said where Command Prompt gets no line (a word holds % or "); the test hands it from the code's constant."""
    cmds = [[str(w) for w in c] for c in cmds]
    p = ps_chained([ps(c) for c in cmds])
    c = " && ".join(cmd(x) for x in cmds)
    b = " && ".join(bash(x) for x in cmds)
    if p == c == b:
        return p
    quoted = [w for x in cmds for i, w in enumerate(x) if not bare(i, w)]
    if any("%" in w or '"' in w for w in quoted):
        assert no_cmd_line, "a word holds % or \": hand the sentence Command Prompt gets instead of a line"
        return "\n".join([PS_LABEL, p, BASH_LABEL, b, no_cmd_line])
    if any(_BASH_OWN.search(w) for w in quoted):
        return "\n".join([PS_LABEL, p, CMD_LABEL, c, BASH_LABEL, b])
    return "\n".join([PS_LABEL, p, BOTH_LABEL, c])


def bash_line(step):
    """The line Git Bash takes from a step said as above: the step itself where it is said once, unlabelled; else the
    line under "In Command Prompt or Git Bash:" or under "In Git Bash:"."""
    lines = step.split("\n")
    if lines[0] not in LABELS:
        return step
    for label in (BOTH_LABEL, BASH_LABEL):
        if label in lines:
            return lines[lines.index(label) + 1]
    raise AssertionError(f"no line for Git Bash in the step: {step!r}")


# P270's cure (ruled 2026-12-13): a step said through a child cmd (cmd /c "set ...") has quotes inside its outer pair,
# so the window's own Command Prompt reads each quoted word and the home bare: an & there cuts the line, a ^ is taken
# out. Where a word or the home holds one, Command Prompt gets no line, as for % or ". A plain line keeps them whole.
CHILD_CUTS = "&^"


def _child_has_no_line(quoted):
    return any(ch in w for w in quoted for ch in '%"' + CHILD_CUTS)


def said_without(cmds, name, no_cmd_line=None):
    """P169 (ruled 2026-12-08): the step for these commands run without the variable `name`, the window keeping its
    own value: PowerShell keeps it, removes it for the chain and puts it back in a finally block; Command Prompt sets
    it to nothing in a child cmd; Git Bash runs each command but pushd or cd under env -u. Each shell on its own line;
    Command Prompt none where a word holds %, ", & or ^ (P270's cure)."""
    cmds = [[str(w) for w in c] for c in cmds]
    p = (f"$pitboardKept = $env:{name}; try {{ Remove-Item Env:{name}; {ps_chained([ps(c) for c in cmds])} }} "
         f"finally {{ $env:{name} = $pitboardKept }}")
    c = f'cmd /c "set {name}=& ' + " && ".join(cmd(x) for x in cmds) + '"'
    b = " && ".join(bash(x) if x[0] in ("pushd", "cd") else bash(["env", "-u", name] + x) for x in cmds)
    if _child_has_no_line([w for x in cmds for i, w in enumerate(x) if not bare(i, w)]):
        assert no_cmd_line, "a word holds a character the child cmd cannot carry: hand the sentence said instead"
        return "\n".join([PS_LABEL, p, BASH_LABEL, b, no_cmd_line])
    return "\n".join([PS_LABEL, p, CMD_LABEL, c, BASH_LABEL, b])


def said_for_home(cmds, home, no_cmd_line=None):
    """P270 (its row, 2026-12-12): the step for these commands run for the Pit Board home `home`, whatever PITBOARD_HOME the
    window holds, the window keeping its own value: PowerShell keeps it, sets it for the chain and puts it back in a
    finally block; Command Prompt sets it in a child cmd (set "NAME=value" quoted whole); Git Bash gives it to each
    command but pushd or cd by env NAME=value. Each shell on its own line; Command Prompt none where a word or the home
    holds %, ", & or ^ (P270's cure)."""
    cmds = [[str(w) for w in c] for c in cmds]
    value = "'" + re.sub("(['‘’‚‛])", r"\1\1", home) + "'"
    p = (f"$pitboardHomeKept = $env:PITBOARD_HOME; try {{ $env:PITBOARD_HOME = {value}; "
         f"{ps_chained([ps(c) for c in cmds])} }} finally {{ $env:PITBOARD_HOME = $pitboardHomeKept }}")
    c = f'cmd /c "set "PITBOARD_HOME={home}"&& ' + " && ".join(cmd(x) for x in cmds) + '"'
    b = " && ".join(bash(x) if x[0] in ("pushd", "cd") else bash(["env", f"PITBOARD_HOME={home}"] + x) for x in cmds)
    quoted = [w for x in cmds for i, w in enumerate(x) if not bare(i, w)] + [home]
    if _child_has_no_line(quoted):
        assert no_cmd_line, "a word holds a character the child cmd cannot carry: hand the sentence said instead"
        return "\n".join([PS_LABEL, p, BASH_LABEL, b, no_cmd_line])
    return "\n".join([PS_LABEL, p, CMD_LABEL, c, BASH_LABEL, b])


def ends_with_step(text, step, pad="    "):
    """The text ends with the step's lines, each set in by pad, and the line before them is no line of the step."""
    want = [pad + s for s in step.split("\n")]
    lines = text.rstrip("\n").split("\n")
    return lines[-len(want):] == want and not (len(lines) > len(want) and lines[-len(want) - 1].startswith(pad))


# P200 (ruling B, 2026-12-06): the status line holds one line, so on Windows its step is PowerShell's line, whole,
# when the whole message fits the width (G6.8: COLUMNS, else 100), else a short pointer to the README's Windows lines.
STEP_LEAD = " · run in PowerShell: "
POINTER = " · Pit Board's {} step: see its README, Windows"


def width(environ=None):
    """G6.8's width: COLUMNS when it is a number above 0 (at least 20), else 100."""
    try:
        c = int((os.environ if environ is None else environ).get("COLUMNS", ""))
        if c > 0:
            return max(20, c)
    except ValueError:
        pass
    return 100


def own_argv(home, *words, python=None):
    """The home's own copy as a Windows shell runs it: Python by its full path on the home's launch.py (P184)."""
    return [python or sys.executable, "-I", os.path.join(str(home), "pitboard", "launch.py")] + list(words)


def status_line(head, home, sub, cols=None, python=None):
    """The status line's message on Windows: head, then PowerShell's whole line for the home's copy with sub when the
    whole fits cols (G6.8's width of this process when not given), else head and the pointer."""
    whole = head + STEP_LEAD + ps(own_argv(home, sub, python=python))
    return whole if len(whole) <= (width() if cols is None else cols) else head + POINTER.format(sub)


def removed_stderr(home, python=None):
    """P200: what a command says on Windows after Claude Code's own uninstall: the sentence, then the home's own step
    whole, each of its lines two spaces in."""
    step = said([own_argv(home, "uninstall", python=python)])
    return ("pitboard: no installed version found\n" + still_in(home) + "; what it left is shown by:\n"   # P247
            + "\n".join("  " + s for s in step.split("\n")) + "\n")


def still_in(home):
    """P247 (ruled 2026-12-09): never "Pit Board was removed by Claude Code" while its home folder is there."""
    return "Claude Code's plugin list has no Pit Board, and Pit Board's files are still in " + os.path.abspath(str(home))
