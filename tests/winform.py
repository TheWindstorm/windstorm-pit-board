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
import re

PS_LABEL, BOTH_LABEL = "In PowerShell:", "In Command Prompt or Git Bash:"
CMD_LABEL, BASH_LABEL = "In Command Prompt:", "In Git Bash:"
LABELS = (PS_LABEL, BOTH_LABEL, CMD_LABEL, BASH_LABEL)

_BARE_ARG = re.compile(r"[A-Za-z0-9_.:=+/-][A-Za-z0-9_.:=@+/-]*\Z")
_BARE_PROGRAM = re.compile(r"[A-Za-z0-9_.-]+\Z")
_BASH_OWN = re.compile(r"[$`!]|\\\\|\\\Z")


def bare(i, w):
    return bool((_BARE_PROGRAM if i == 0 else _BARE_ARG).match(w))


def ps(argv):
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


def ends_with_step(text, step, pad="    "):
    """The text ends with the step's lines, each set in by pad, and the line before them is no line of the step."""
    want = [pad + s for s in step.split("\n")]
    lines = text.rstrip("\n").split("\n")
    return lines[-len(want):] == want and not (len(lines) > len(want) and lines[-len(want) - 1].startswith(pad))
