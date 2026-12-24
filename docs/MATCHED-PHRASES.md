# Words of other programs that Pit Board matches

Pit Board asks other programs in the ways made for programs: an exit code, a field, a format string. Words that a
program prints for a person can change with its version and with the language the computer is set to. So every
phrase of that kind that Pit Board's code matches is listed on this page, and a test
(`tests/test_g18_1_p69_matched_phrases.py`) holds the page against the code. The suite fails when the code matches a
phrase that is not listed here, when a phrase listed here is no longer matched, and when a place in `pitboard/*.py`
runs another program and is not in the second table.

## The phrases

All of them are matched in one place: the error text of a `claude plugin` command that failed (`setup --folder` and
`uninstall`; the function `error_text` in `pitboard/leave.py`). Whether the command worked is decided by its exit
code alone. The phrases only choose what is shown with a failure: where Claude Code's error starts, which of its
progress lines are left out, and whether the plain-words lines about GitHub over SSH are put above it. When a phrase
is not found (another version, another language), the error is still shown: from the first line of its error
output (or of all it printed, when the error output is empty), 12 lines at most, without those plain-words lines.

| Program | Phrase | Version seen | In another language | What it decides |
|---|---|---|---|---|
| Claude Code | `✘` | 2.1.280, 2.1.330 and 2.1.332 | not translated, seen on Ubuntu 24.04 set to German | The first line that starts with it is where the shown error starts. |
| Claude Code | `SSH not configured, cloning via HTTPS:` | 2.1.330 and 2.1.332 | not translated, seen on Ubuntu 24.04 set to German | A line that starts with it is a progress line and is left out. |
| Claude Code | `HTTPS clone failed, retrying with SSH` | 2.1.330 and 2.1.332 | not translated, seen on Ubuntu 24.04 set to German | With its colon at the start of a line: a progress line, left out. Anywhere in the output: the plain-words lines say that HTTPS was tried first. |
| ssh | `Host key verification failed` | OpenSSH 9.6p1 (Ubuntu 24.04), inside Claude Code's error on 2.1.332; before that, its version not noted, on 2.1.280 (Linux) and 2.1.330 (macOS) | not translated, seen on Ubuntu 24.04 set to German | Anywhere in the output: the plain-words lines are put above the error (GitHub accepted no key from this account, and what to do). |
| ssh | `Permission denied (publickey)` | OpenSSH 9.6p1 (Ubuntu 24.04), inside Claude Code's error on 2.1.332; before that, its version not noted, on 2.1.280 | not translated, seen on Ubuntu 24.04 set to German | The same as the line above. |

The column "In another language" takes one of three values:

- `translated`: seen in another language on a computer set to it.
- `not translated, seen on <system>`: read on that system, set to another language, and printed in the same words.
- `believed not translated`: not yet read on a computer set to another language.

The read was made on 2026-11-26: a stock Ubuntu 24.04 set to German (`de_DE.UTF-8`; `ls` answered in German there,
and `git` typed by hand printed `Klone nach`), Claude Code 2.1.332, OpenSSH 9.6p1, no key and no sign-in. A
`claude plugin install` of a repository that is not there, once with no host key known for github.com and once with
it known, printed all five phrases in the same words as with the stock language; Claude Code's own run of git
printed `Cloning into` in English there too. The test now refuses `believed not translated` in every version.

The `claude plugin` command runs with the person's own language settings, and the same test holds that. If a phrase
is ever seen translated, that one command, and nothing else, is moved to the C language (`LC_ALL=C.UTF-8`, with
`LANGUAGE` removed): never Pit Board's own environment, never a session's, and never plain `C`. On a Mac that has
no `C.UTF-8` (seen on macOS 13) a command whose answer carries names or `✘` is not moved at all.

## Every place that runs another program

| Where | Program | How its answer is read |
|---|---|---|
| `pitboard/leave.py: claude` | `claude plugin ...`, for `uninstall` | The exit code decides. A failure's text is shown, through the phrases above. |
| `pitboard/folder.py: _claude` | `claude plugin ...`, for `setup --folder` | The same as the line above. |
| `pitboard/folder.py: apply` | The same `claude plugin ...`, handed on so that Ctrl-C ends the wait for it | Nothing: the line above reads the answer. |
| `pitboard/folder.py: _asked` | `ps -U <uid> -o pid=,args=`, and where there is no `/proc` (a Mac) `lsof -a -p <pid> -d cwd -Fn` | The exit code, and the fields those options print for programs. No words. |
| `pitboard/cli.py: _tmux` | `tmux -u display -p -t <pane> <format>` | The exit code, and the value of the format it was given: a session's or a window's name, and for setup's plan tmux's version (`#{version}`) and the feature list of the terminal attached (`#{client_termfeatures}`, where the name `hyperlinks` is looked for as one of its comma-separated fields). No words. |
| `pitboard/shortcut.py: _tmux` | `tmux -u display-message -p "#{version}"`, and only when a running tmux answers it `tmux -u list-keys -T prefix`; else `tmux -u -V` (for `pitboard shortcut` alone) | The exit code; tmux's version, for its two numbers; and its list of keys, a line `bind-key ... -T prefix <key> <command>` for each: the key, and whether the command holds Pit Board's own line. A list that is empty or of another form is "could not be read". No words. |
| `pitboard/stablecopy.py: _answers` | Pit Board's own launcher: `pitboard version` | The exit code, and the shape of Pit Board's own first line. |
| `pitboard/setup.py: (module)` | The time limit inside the status line script: a few lines of Python that start Pit Board's own `pitboard status` | Its output is passed on byte for byte, with its exit code. Past the limit the last count Pit Board kept in its own folder is shown in its place, or none. Nothing in the output is read. |
| `pitboard/setup.py: python_on_path` | `python --version`, for setup on Windows (W-SEGMENT): which Python the status line setting names | The exit code, and Python's own version line, `Python <major>.<minor>...`, read for the version number only; with no version, whether the path is the Microsoft Store's alias. No other words. |
| `pitboard/setup.py: py_runs` | `py -3 --version`, for setup on Windows: whether the hooks' last try starts a Python | The exit code, and Python's own version line, read for the version number only. No other words. |
| `pitboard/winline.py: run_own` | The person's own status line command, in Git Bash or else in PowerShell, from the status line wrapper on Windows | Its output is passed on, with the line feeds at its end taken off as the shell's `$( )` does. Nothing in it is read, and not its exit code. |
| `pitboard/winline.py: capped` | Pit Board's own `pitboard status`, from the status line wrapper on Windows, under the 1-second cap | The exit code: on 0 its output is passed on as `$( )` would; on any other, or at the cap, nothing of it is shown. Nothing in it is read. |
| `pitboard/winline.py: _start_in_job` | The same `pitboard status` as the line above, started inside a Windows job object | Nothing: it starts the program for `capped`, which reads the answer. |
| `pitboard/alarm.py: start` | Everything the alarm starts: `systemctl --user`, `launchctl`, `schtasks` and `whoami /user /fo csv /nh`; the notice's program (`notify-send`, `osascript`, Windows PowerShell); PowerShell for the profile's path; each joined tool's own command (Pit Board: `pitboard alarm --waits`); the person's own `send` command | The exit code. For `launchctl print` which one: 0 loaded, 113 not loaded, 112 or 125 no desktop, any other "could not be read". Of a failure the program's own words are shown and never matched. Read by their form: the account's number (`S-1-...`), PowerShell's two lines (the policy's name, as its own `Get-ExecutionPolicy` gives it, and a path), the task's own name in the list `schtasks /Query /FO CSV /NH`, and a tool's JSON. |
| `pitboard/cli.py: cmd_alarm` | The alarm's installed copy, for `pitboard alarm ...` | Its output is passed on whole, with its exit code. Nothing in it is read. |
| `pitboard/leave.py: alarm_off` | The alarm's installed copy, `alarm.py leave pit-board`, for `uninstall` | The JSON it prints for programs: what went and what is left. Not its exit code. |

The shell scripts (`bin/pitboard`, and the status line script that setup writes) start Python, Pit Board itself,
`cat`, `date` and the person's own status line command. They match no words either: an output is passed on whole,
and the session's id and name are taken from the keys of the JSON that Claude Code hands a status line.

Pit Board runs no `git`.
