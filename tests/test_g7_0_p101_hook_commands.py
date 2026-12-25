"""P101 (G7.0): every command in hooks/hooks.json, whatever its shape, names the plugin's folder through Claude
Code's variable, and that variable and every other variable in it stand inside double quotes.

Until this test, one test compared the four commands with one exact text. A command of another shape (the plan has
some for later hooks) would be written against a new text, and nothing would say whether its variables are quoted: a
plugin folder or a home with a space in its path would then split the command. A command this check cannot read (a
command substitution, a quote left open) is a problem, not a pass.
"""
import json
import os

from hookline import sh_of

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VAR = "CLAUDE_PLUGIN_ROOT"
NAME_START = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz_"
NAME_MORE = NAME_START + "0123456789"


def commands(hooks):
    """Every (event, command) in a hooks file's object, whatever the nesting under each event."""
    found = []

    def walk(event, node):
        if isinstance(node, dict):
            if isinstance(node.get("command"), str):
                found.append((event, node["command"]))
            for v in node.values():
                walk(event, v)
        elif isinstance(node, list):
            for v in node:
                walk(event, v)

    for event, node in (hooks.get("hooks") or {}).items():
        walk(event, node)
    return found


def problems(event, command):
    """What is wrong with one hook command, each line naming the event and the variable. The command is read one
    character at a time the way a POSIX shell reads quotes; what this reader does not know is a problem."""
    out, quote, i, named = [], None, 0, set()
    n = len(command)
    while i < n:
        c = command[i]
        if quote == "'":
            if c == "'":
                quote = None
            elif c == "$" and i + 1 < n and (command[i + 1] in NAME_START or command[i + 1] == "{"):
                name = command[i + 1:].lstrip("{")
                name = name[: next((k for k, ch in enumerate(name) if ch not in NAME_MORE), len(name))]
                out.append(f"{event}: ${name} stands in single quotes, where it is not the variable at all")
            i += 1
            continue
        if c == "\\":
            i += 2                                         # the next character is taken as it is
            continue
        if c == "`" or command.startswith("$(", i):
            out.append(f"{event}: a command substitution at character {i + 1}: this check cannot read it")
            i += 1
            continue
        if c == "$" and i + 1 < n and (command[i + 1] in NAME_START or command[i + 1] == "{"):
            j = i + 2 if command[i + 1] == "{" else i + 1
            k = j
            while k < n and command[k] in NAME_MORE:
                k += 1
            name = command[j:k]
            if command[i + 1] == "{" and (k >= n or command[k] != "}"):
                out.append(f"{event}: ${{{name} is no plain variable: this check cannot read it")
            if quote != '"':
                out.append(f"{event}: ${name} stands outside double quotes")
            named.add(name)
            i = k
            continue
        if c == "$" and i + 1 < n and command[i + 1] in "0123456789@*#?$!-":
            if quote != '"':
                out.append(f"{event}: ${command[i + 1]} stands outside double quotes")
            i += 2
            continue
        if c in "'\"" and quote is None:
            quote = c
        elif c == '"' and quote == '"':
            quote = None
        i += 1
    if quote:
        out.append(f"{event}: a {'double' if quote == chr(34) else 'single'} quote is left open: this check cannot "
                   "read the command")
    if VAR not in named:
        out.append(f"{event}: the command does not name the plugin's folder through ${VAR}")
    return out


GOOD = ('R="${CLAUDE_PLUGIN_ROOT}"; [ -f "$R/pitboard/launch.py" ] || exit 0; P=python3; '
        'exec "$P" -I "$R/pitboard/launch.py" hook stop')
PLANTED = [   # (what is planted, the command, what each of its problems must name)
    ("the quotes dropped at the variable", GOOD.replace('R="${CLAUDE_PLUGIN_ROOT}"', "R=${CLAUDE_PLUGIN_ROOT}"),
     ["$CLAUDE_PLUGIN_ROOT stands outside double quotes"]),
    ("the quotes dropped at a variable set from it", GOOD.replace('[ -f "$R/pitboard/launch.py" ]',
                                                                   "[ -f $R/pitboard/launch.py ]"),
     ["$R stands outside double quotes"]),
    ("the quotes dropped at a third variable", GOOD.replace('exec "$P"', "exec $P"),
     ["$P stands outside double quotes"]),
    ("single quotes in place of double", GOOD.replace('"$R/pitboard/launch.py" hook', "'$R/pitboard/launch.py' hook"),
     ["$R stands in single quotes"]),
    ("a command that does not name the variable", "exec python3 -I /opt/pit-board/pitboard/launch.py hook stop",
     ["does not name the plugin's folder through $CLAUDE_PLUGIN_ROOT"]),
    ("a command substitution", 'R="$(dirname "${CLAUDE_PLUGIN_ROOT}/x")"; exec python3 -I "$R/pitboard/launch.py"',
     ["a command substitution"]),
    ("a quote left open", 'R="${CLAUDE_PLUGIN_ROOT}; exec python3 -I "$R/pitboard/launch.py" hook stop',
     ["quote is left open"]),
    ("a variable with a default in its braces", 'exec python3 -I "${CLAUDE_PLUGIN_ROOT:-/opt}/pitboard/launch.py"',
     ["is no plain variable"]),
    ("the shell's own arguments outside quotes", GOOD + " $@", ["$@ stands outside double quotes"]),
]


def test_G7_0_P101_every_hook_command_names_the_plugins_folder_and_quotes_every_variable():
    """The file's own commands, whatever their shape, then the planted ones: each planted fault is found, under the
    event's name and the variable's, and a command of another shape that is right has no problem."""
    with open(os.path.join(ROOT, "hooks", "hooks.json"), encoding="utf-8") as f:
        own = commands(json.load(f))
    assert len(own) >= 4, own                                  # the four of this release; a later one is read too
    faults = [p for event, command in own for p in problems(event, sh_of(command))]   # what sh runs of it (P238)

    assert problems("Stop", GOOD) == [], problems("Stop", GOOD)
    other_shape = {"hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": GOOD}]}],
                             "Notification": {"deep": {"er": [{"command": 'exec "${CLAUDE_PLUGIN_ROOT}/bin/x"'}]}}}}
    assert [e for e, _ in commands(other_shape)] == ["PreToolUse", "Notification"]
    assert [p for e, c in commands(other_shape) for p in problems(e, c)] == []
    for what, command, must_name in PLANTED:
        got = problems("Stop", command)
        for words in must_name:
            if not any(p.startswith("Stop: ") and words in p for p in got):
                faults.append(f"planted, {what}: no problem names \"{words}\" under its event; got {got}")
    assert not faults, "\n".join(faults)
