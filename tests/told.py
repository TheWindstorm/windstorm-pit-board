"""P20: the reading of a numbered block ("tell the person 1 of N: ..."), printed last, for the tests whose stop's
step moved out of a "Next step:" line and into it. Not a test file."""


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
