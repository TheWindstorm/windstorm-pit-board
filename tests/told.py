"""P20: the reading of a numbered block ("tell the person 1 of N: ..."), printed last, for the tests whose stop's
step moved out of a "Next step:" line and into it. Not a test file."""
import os
import re

# The line above the block, for an agent and for the person's own eyes: with the block's count, and in the second form
# where a step in it is said by the name of each of Windows' windows (one number, several lines).
PASTE = re.compile(r"Give the person (?:the (?:(\d+) )?numbered lines? below whole, word for word, numbers included|"
                   r"everything below, word for word, with its numbers and the name of each window):")
HERE = re.compile(r"Read (?:the (?:(\d+) )?numbered lines? below|everything below) before anything changes:")
# The mark's line (P370): on Windows its path makes it one line for each window
WITH_THE_LINE = "with the line below" + (" that is under your window's name" if os.name == "nt" else "")
WINDOWS = ("In PowerShell:", "In Command Prompt:", "In Git Bash:", "In Command Prompt or Git Bash:")


def head_faults(lines, head):
    """What is wrong with the line above the block (`lines`: the block's own, under it): the count it gives, and whether
    it calls lines what is said for each window."""
    got = (PASTE.fullmatch(head) or HERE.fullmatch(head))
    if not got:
        return [f"no head line of a block: {head!r}"]
    n = sum(ln.startswith("tell the person ") for ln in lines)
    each = any(ln.strip() in WINDOWS for ln in lines)
    if each == ("numbered line" in head):
        return [f"the head does not fit the block, which says a step {'for each window' if each else 'once'}: {head!r}"]
    if not each and int(got.group(1) or 1) != n:
        return [f"the head counts {got.group(1) or 1} and the block holds {n}"]
    return []


def told(text):
    """The block printed last, read back: (each numbered item's words with its wraps joined, the line to type that
    stands on a line of its own under the last item, or None). None when the last thing printed is no block. On
    Windows (P216) the step is said in each shell's own form, a label over each: then "the line" is those lines,
    joined by a line feed, the first of them "In PowerShell:"."""
    lines = text.rstrip("\n").split("\n")
    starts = [i for i, ln in enumerate(lines) if ln.startswith("tell the person 1 of ")]
    if not starts:
        return None
    items, line = [], None
    for ln in lines[starts[-1]:]:
        if ln.startswith("tell the person "):
            items.append(ln.split(": ", 1)[1] if ": " in ln else "")
        elif ln.startswith("    "):
            if line is not None and line.split("\n")[0] != "In PowerShell:":
                return None
            line = ln.strip() if line is None else line + "\n" + ln.strip()
        elif ln.startswith("  ") and line is None:
            items[-1] += " " + ln.strip()
        else:
            return None
    return items, line


def step_line(text):
    """The line to type of a block whose last item ends "then run:", else None."""
    got = told(text)
    return got[1] if got and got[0][-1].endswith("then run:") else None
