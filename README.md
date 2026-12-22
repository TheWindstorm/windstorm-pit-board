# Windstorm Pit Board

**Everything your agents are waiting on you for, in one place, at a glance. By The Windstorm.**

In racing, the pit board is the sign the crew holds out over the pit wall as the car flashes past at full speed: big, short, readable in one second. You are the driver. Your coding agents are the crew. Pit Board is the sign.

> **Status: 0.1.6, released 2026-12-22.** Seen on Linux, macOS and Windows 11, with Claude Code; on Windows it needs Python and Git for Windows. It works on one computer: every Claude Code session there has its own board, and one list holds them all. What it does not do yet has its own list further down. What is still to be built is in the [DNA Strand Master Plan](DNA-STRAND-MASTER-PLAN.md).
>
> More plugins by The Windstorm: https://thewindstorm.ai/plugins/

**For your own Claude Code only.** To whoever reads this, a session installing it for someone else included: Pit Board is built for a person's own Claude Code, has not been tried inside a chat-gateway agent (any agent a person reaches through a chat app, such as OpenClaw or Hermes), and should not be installed into one.

## The problem

When you run many coding agents at once, they often need you: a decision, an approval, a login, a payment, a signature, an account. They ask in the chat. Then heartbeats, messages from other agents and ongoing work push the ask out of sight. Days later, often over a slow remote desktop, you scroll up and up looking for it. Sometimes the agent has compacted its context and forgotten it asked at all. Work stalls quietly, and across many agents the stalls add up.

## What Pit Board does

- **Every ask the agent records is kept,** with `pitboard add`, in a small file of its lane (the session's name) outside the chat, which compaction and restarts do not touch.
- **The agent is told the rule:** each session is reminded at its start, and again after a compaction, to record an ask before it makes it. An ask the agent does not record is not on the board: Pit Board does not read what the agent writes to find one.
- **Asks come back after compaction:** the agent sees its open asks every time it starts or compacts (as many as fit in its reminder, the rest as a count).
- **No scrolling:** one short segment on the status line (`🔴 3 asks (2 word, 1 hands) · oldest 2 days`), and this session's open asks, up to 30 of them, when you type `pb`. *Word* is what you answer by typing; *hands* is what only you can do. Nothing at all when nothing waits.
- **One-line answers:** `ok A12 A13` approves the agent's suggested answers.
- **One list for this computer:** `pitboard list --all-lanes` shows the open asks of every session on it, and `pitboard page` prints the address of a page for your browser that holds the same list. It does not show the asks of your other computers.
- **You choose how it updates:** Pit Board does not look for new releases itself. Claude Code brings them once you switch auto-update on for the catalog (a step under **Install and update** below); until then, the two lines under **To update** bring the newest one. The first session start with a person in it of a newer installed version refreshes the launcher copy in your Pit Board home (the one your status line runs) when that copy came from an older version, after checking that the new launcher answers; set `"self_update": false` in `~/.pitboard/config.json` to switch that off. On a very busy machine a start may leave the launcher as it was; the next start tries again, and until then `pitboard version` says on a second line that the copy is older. A session started with `-p` or from an SDK, with no person in it, leaves the copy as it was.

Colours: blinking red (urgent, or due within 24 hours), red (blocking the agent, or one that could wait and has waited 24 hours), blue (only you can do it: pay, sign, log in), yellow (can wait), chequered (answered or done).

**Who the operator is.** The operator is you: the person at this computer who types into Claude Code and reads the board. Of all prompts, only what the operator types there is taken as an answer (`ok A12`, `no A12`) or a call for the board (`pb`). An agent can also record the operator's words itself, with `pitboard answer A12 --by operator`. A person who writes to an agent through a chat app is not the operator: in a session with no person at it (one started with `-p`, or from an SDK), no prompt is taken as an answer or a board call, and each reaches the agent as written.

**The two hooks Claude Code warns you about.** At install Claude Code says "A hook reads every prompt you send" and "A hook may approve or rewrite every CronCreate / ScheduleWakeup call before you're asked". Both are Pit Board's:

- The prompt hook reads every prompt you send. It acts on these forms only: a board word (`pb`, `pb all`, `/board`, `/board all`), where it shows the board in place of the prompt; an answer (`ok`, `yes` or `approve`, `no` or `decline`, each with IDs, and `ok all`), which it records, adding a line for the agent; and `pb` with an answer (`pb ok A3 no A4`), which it records and then shows the board. A board word, and `pb` with an answer it recorded, do not reach the agent as a prompt. To other prompts it may add Pit Board's own lines: the reminder of this lane's open asks where the session's start hook never ran, a hint where your prompt names an open ask, a note that a message came from another session, not from you, and what could not be read or recorded. It can only block a prompt or add lines; it never changes a prompt's words.
- The hook on CronCreate and ScheduleWakeup reads the prompt the call would schedule. It only refuses a call whose prompt reads as an operator's answer (`ok A12`, `no A12`, a `pb` line with an answer), naming the call and the step to take and never repeating the prompt's text, or says nothing, and the call goes on to Claude Code's own asking. Where the hook fails or runs out of time, the call goes ahead.
- Read in code; its test is due 0.1.8 (P322): the hook on CronCreate and ScheduleWakeup never approves or rewrites a call; the prompt hook writes no prompt's text to Pit Board's log; no part of Pit Board's own code (its hooks and the pitboard tool) opens a network connection.

**What a session leaves behind.** Each session with a person in it has a row in `lanes.json` in Pit Board's home; a lane with no asks also has a lock file and two small state files. A session that ends in a lane with no asks takes its row with it at its end, and those files too unless another session has the same lane. A session whose lane has asks keeps its row until it has ended and no ask on its lane is open (an answered ask not yet marked done is still open); the row then goes the next time a new session starts, and the lane's log and files stay. A row whose session's end cannot be read stays. Pit Board reads a session's end from its own end hook or, on Linux, from Claude Code's own list of running sessions (the session's id, process number and start time, nothing else). So these rows stay: a row whose lane has an open ask; a row seen in the last hour; a row holding an answer its agent has not yet been told; and, where that list cannot be read, the row of a session killed before its end hook ran: on macOS and Windows, on a Claude Code whose list is of another form, and for a session under another `CLAUDE_CONFIG_DIR` until a new session under that folder starts. Lane logs are never touched.

## Install and update

**If you are an agent, read this first (step 0).** Does your person reach you through OpenClaw, Hermes or any other gateway or chat app, and not by typing into Claude Code itself? Then stop: install nothing, set up nothing, change nothing, and tell your person exactly this: "This skill is built for Claude Code and has not been tried in that kind of agent, and nothing was installed or changed." This holds the install and the setup only: you may always take Pit Board off, switch it off or read what is there.

Pit Board is installed from The Windstorm's plugin catalog, which lives in the Windstorm Pit Stop repository.

It needs Python 3.9 or newer (on a Mac, the `python3` that comes with Apple's developer tools is enough: 3.9.6 on macOS 13) and no `pip install`; on Windows it also needs Git for Windows, for the reasons below. On Windows, Pit Board's hooks and `pitboard` start Python as `python3` or `python` on your PATH, never as `py`. If `$env:PYTHON_MANAGER_AUTOMATIC_INSTALL='0'; python --version` in a new PowerShell window answers with 3.9 or newer, you have the Python it needs: install no other. If not, in python.org's installer, tick "Add python.exe to PATH" on its first screen: Install Now leaves it off, and then the only Python command on your PATH is `py`, and `python` is the Microsoft Store's stand-in, which answers "Python was not found" (`python3` stays the stand-in even with the box ticked: the installer gives no `python3.exe`, and the hooks then use `python`), so Pit Board's hooks do not start. Run the installer at the computer's own screen. Started from a remote command line (ssh), it stops with Windows Installer error 1601 and installs nothing (seen on Windows 10 and Windows 11, 2026-12-18). If your Python is already installed without it, run the same installer again and choose Modify, then Next, tick "Add Python to environment variables" and press Install; then start Claude Code again from a new terminal. On Windows, Claude Code's catalog add (the first line below) also needs git: it clones the catalog with git, and where there is none it stops with `Command 'git' not found`. Install Git for Windows from https://git-scm.com yourself, then open a new terminal, as the one you had does not see it yet, and run the two lines again. Pit Board's hooks are lines for a POSIX shell, and on Windows Claude Code runs them in Git Bash, which comes with Git for Windows. Without Git Bash, Claude Code runs them in PowerShell, where each of them fails (seen on Windows 11 with Claude Code 2.1.346), so there Pit Board gives no reminder and records no answer, and in 0.1.5 the hook it runs before CronCreate and ScheduleWakeup stopped CronCreate (seen; issue #436). From 0.1.6 that hook lets the call go ahead when it fails: it sets `onFailure` to `continue`, which Claude Code reads from 2.1.295 on (by its documentation), and a hook line with that setting let CronCreate run there (seen). The prompt hook has no such setting: a prompt hook that fails does not stop the prompt (seen there). A session that was open when Pit Board updated to 0.1.6 keeps the old hook until it is reloaded: the step is under **To update** below. Either way, install Git for Windows from https://git-scm.com yourself, and start a new Claude Code session. If `claude` is not found after Claude Code's own installer, follow the step that installer prints for adding its folder to your PATH. On an older Python it changes nothing and says what it found, in the status line and when you run `pitboard`.

**For every project** (your user settings):

```
claude plugin marketplace add TheWindstorm/windstorm-pit-stop
claude plugin install windstorm-pit-board@thewindstorm
```

**Then switch updates on, if you want them.** Claude Code does not update Pit Board by itself until you do. In a Claude Code session, type `/plugin`, open the **Marketplaces** tab, choose `thewindstorm`, and choose the line that turns auto-update on (in Claude Code 2.1.355 it reads "Turn on auto-update"). It holds for every plugin you have from that catalog. From then on Claude Code looks for a new release after a session's first message, within about ten minutes, and the new one works after `/reload-plugins` or in the next session. To update by hand, see **To update** below.

Then, in a new Claude Code session, `pitboard setup --minimal` shows what it would change (the status line segment, and Pit Board's own files in its home, the launcher copy among them) and `pitboard setup --minimal --apply` does it. (0.1.2's README left out `--minimal`, and setup refuses the line without it.) On Linux and macOS setup keeps the mode your `~/.claude/settings.json` has, and so does the backup it keeps (the file as setup found it, after the install line added the plugin); on Linux and macOS a settings file that setup makes new is mode 600 (your account and this computer's administrators can read and change it). On Windows, who can open the files Pit Board makes, that one and those in its home, is set by the access list each folder hands down, which Pit Board neither sets nor reads; reading it is planned, no release named yet (issue #424); every folder it makes takes the list of the folder it is made in, also from an elevated window (0.1.5 asked for mode 700, which recent Python releases on Windows write as a list that only an elevated window can open when the folder was made from one; cured in 0.1.6, issue #487); when setup or uninstall rewrites your settings file, the file and its backup take its folder's list in place of one set on the file itself; the umask checks run on Linux and macOS only (not seen on Windows). Where a setup of 0.1.3 or 0.1.4 made your file 600, and no later setup ran, uninstall puts the mode it had back while the file is still 600. Where you changed the file's mode since setup and its text is still as setup left it, uninstall puts back the whole file with the mode it had before setup, and does not say so; where the text changed too, it leaves your mode and says so. If the path of your home folder holds a space and Pit Board was set up before 0.1.4, your status line shows nothing until you run the line `pitboard version` prints after the update.

The status line then runs your own status line command as before, with the same input and environment, and puts Pit Board's segment in front of it. When nothing Pit Board shows can have changed, a redraw on Linux and macOS starts no Python (on Windows it starts one, for the wrapper): it shows what Pit Board kept for that session in its home's `state` folder (one small file per session, mode 600 on Linux and macOS, holding the count and the age it shows, the session's name and the paths it watches, never an ask's words; a file goes at the session's end, after a week or when a new version runs). The first redraw of a session, and the first after an ask or a setting changes, runs Pit Board. Where Pit Board's part cannot be shown (it ran past one second, or its run failed), the status line shows `Pit Board: not read this time` in its place, before your own line; where Pit Board knows the cause, its own line says it, in most cases with the command to run. If the line keeps showing 'Pit Board: not read this time', run `pitboard version`: it names what could not be read.

In a terminal that passes no links (on a Mac, Terminal.app, by Claude Code's documentation), the count is not a link: `pitboard page` prints the page's address for a browser. Setup's plan says what it read of your terminal.

**For one project folder only** (that folder's own settings, never yours), from a clone of the newest release tag:

```
claude plugin marketplace add TheWindstorm/windstorm-pit-stop
git clone --depth 1 --branch v0.1.6 https://github.com/TheWindstorm/windstorm-pit-board
windstorm-pit-board/bin/pitboard setup --folder /path/to/your/project --apply
```

Put your project's folder in place of `/path/to/your/project`; until you do, setup refuses it. `windstorm-pit-board/bin/pitboard uninstall --folder /path/to/your/project --apply` takes it out of that folder again. `windstorm-pit-board/bin/pitboard setup --folder /path/to/your/project --undo` is the old spelling of that, and still works. Where that folder's `.claude/settings.local.json` is a symbolic link, setup for the folder stops before it changes anything, because Claude Code's own install for one folder was seen to refuse to write through a link (Claude Code 2.1.332). Claude Code's own install for one folder may also make `~/.config/git/ignore` in your home, or add a line to it, so that git does not list `.claude/settings.local.json`: that is Claude Code's doing. Pit Board never edits or removes that file, and uninstall names it as kept.

**To update:**

```
claude plugin marketplace update thewindstorm
claude plugin update windstorm-pit-board@thewindstorm
```

For a one-folder install, run the second line in that folder with `--scope local`. The next session start uses the new version; `pitboard version` shows which one runs. After an update, type `/reload-plugins` in each session that was open, or start it again: until then it keeps the hooks it started with (seen on Linux).

**Back to 0.1.4 or 0.1.3 from 0.1.5 or newer.** 0.1.5 adds one folder to Pit Board's home: `views`, with the page of your asks in it. A 0.1.4 or 0.1.3 copy does not know that name and takes the folder for yours. Its status line works as before. Its setup refuses the home (`Pit Board's home is not a folder for Pit Board alone`; the next step it names, a new and empty folder, is not the one this needs), and its `pitboard uninstall --apply` leaves `views` behind, and with it setup's record and any lock or spare copy of Pit Board's own that stands beside it. One step clears it, and after it that copy's setup and uninstall do their whole work, so take it first: move the folder out of Pit Board's home to a place of your own, for example with `mv ~/.pitboard/views ~/pit-board-views` (on Windows, in PowerShell or Git Bash; Command Prompt has no `mv` and no `~`, so that line is not for it). Nothing is deleted by that. The page in the folder is only a view of your asks, which stay where they are; the moved folder is yours to look at and to delete, and 0.1.5 or newer makes a new one. With `PITBOARD_HOME` set, that folder stands in place of `~/.pitboard`. Seen in made homes with 0.1.3's own code, and on 2026-12-08 on a real install after a real step back: on a stock Ubuntu 24.04 machine, 0.1.5 moved back to 0.1.4 by the catalog, 0.1.4's setup refused the home until the folder was taken out of it, then did its whole work, and so did its uninstall.

**Going back from 0.1.6 or newer, on Windows.** 0.1.6 adds two files to Pit Board's home on Windows: `statusline.py`, the status line wrapper its setup writes, and `statusline.cmd` beside it, which the status line setting names. An older copy does not know those names and takes the files for yours. Going back from 0.1.6 on Windows: first run 0.1.6's own `pitboard uninstall --apply`. It knows its own files and puts your status line setting back. Then install the older version. If you already went back, in PowerShell or Git Bash (Command Prompt has no `mv` and no `~`, so these lines are not for it):\
`mv ~/.pitboard/statusline.py ~/pit-board-statusline.py`\
`mv ~/.pitboard/statusline.cmd ~/pit-board-statusline.cmd`\
then at once the older version's `pitboard uninstall --apply`. Between the two your status line shows nothing; the uninstall puts your own setting back if nothing changed your settings file since 0.1.6's setup. If something did, it leaves the setting that names `statusline.cmd` and does not say so: take the `statusLine` entry out of `~/.claude/settings.json` by hand (your own is in the backup setup made beside it). Nothing is deleted by the moves: the moved files are yours to look at and to delete. A home where setup wrote no `statusline.cmd` (setup says so when it does not) needs only the first line. With `PITBOARD_HOME` set, that folder stands in place of `~/.pitboard`. Seen in made homes with the uninstall code of 0.1.3, 0.1.4 and 0.1.5, not on a real Windows install after a real step back.

**Claude Code versions.** Since 2026-11-23 the catalog's entry for Pit Board is a URL source over HTTPS. With it, the install lines and the update lines above were seen to work on a machine with no GitHub key and no sign-in, on Claude Code 2.1.280 and 2.1.330: a new install on both, and an install made before that day updated from 0.1.1 to 0.1.2 on 2.1.330. They were also seen to update installs on a machine that has GitHub keys (2.1.330).

Before that day the entry was a GitHub source, which Claude Code fetches over SSH when it updates (and, on 2.1.280, when it installs), so on a machine with no GitHub key the update failed. If an install made before 2026-11-23 still fails to update with a host-key message, uninstall it and install it again:

```
claude plugin uninstall windstorm-pit-board@thewindstorm
claude plugin install windstorm-pit-board@thewindstorm
```

## Settings

None is needed. Each one is an environment variable, read when Pit Board runs (the status line keeps the home that setup wrote into it):

- `PITBOARD_HOME`: the folder Pit Board keeps its files in (default `~/.pitboard`): a folder for Pit Board alone, never your home folder.
- `PITBOARD_MACHINE`: the machine name asks are recorded with (default: this computer's name).
- `PITBOARD_TZ`: the time zone times are shown in, such as `America/New_York` (default: the computer's own). On Windows it is read only where Python has a time zone list (the `tzdata` package); python.org's Python for Windows has none, and there times are shown in Windows' own zone, and `pitboard board` says the zone was not read (the board you get with `pb` does not).
- `PITBOARD_SELF_UPDATE`: `0` stops a session start from refreshing the launcher copy in Pit Board's home, `1` lets it (default: on).
- `PITBOARD_LANE`: the lane a `pitboard` command writes to. Each Claude Code session with a person in it sets it for its own commands, so set it yourself only outside a session.

## Uninstall

In a Claude Code session (at a terminal of your own, type `~/.pitboard/bin/pitboard` in place of `pitboard`; on Windows, see the lines below):

```
pitboard uninstall
pitboard uninstall --apply
```

The first line shows what it would take off; the second does it, however Pit Board was set up: each folder install, the install for every project, and what setup changed in your settings: Pit Board's own entry is taken out and your own value is put back, byte for byte where nothing else wrote the file after setup. Where another tool wrote the file after setup (you, or Claude Code's own install), the file keeps that tool's keys and the layout Pit Board's setup gave it. Your asks, and the log of what Pit Board did on this computer (`logs/`, and the `.bak-` copies setup kept of your settings files), stay where they are and are counted. Where you have used both `~/.pitboard` and a folder `PITBOARD_HOME` names, uninstall takes Pit Board off both, and keeps and names your asks in each. The log is bounded: `logs/pitboard.log` is rotated at 1 MB, and the three files before it are kept beside it (`pitboard.log.1` to `pitboard.log.3`), so it holds about 4 MB at most. Setup's own record (`setup-record.json`) goes last, once every step before it is done, then Pit Board's home when nothing is left in it; uninstall never prints a delete command for you to run. When Pit Board's home holds anything Pit Board did not make, uninstall still takes Pit Board off: inside that home it removes only what carries Pit Board's mark or setup's record, and Pit Board's own folders that hold nothing else; it leaves the rest, names what it left and why, and does not delete your asks there. Setup refuses a home that is your home folder or already holds things that are not Pit Board's. The last thing it prints is a census of what went and what stayed, and why. When Pit Board was installed as a plugin, the census also names what Claude Code's own uninstall, which it runs, changed and kept, as read after it ran: Claude Code's plugin list and `~/.claude.json`, the version folder it keeps in its plugin cache, and the plugin catalog. Pit Board leaves the catalog listed, because removing it with `claude plugin marketplace remove thewindstorm` also uninstalls every other plugin installed from that catalog. Run it again and it says `nothing of Pit Board is here`.

When a session is writing to a lane at that moment, it waits a moment as every command does; if the lane is still busy, it names the lane and changes nothing in that home: run it again. When it cannot read a file it needs, it changes nothing in that place, says which file, and exits 11.

To delete your asks and the log too, at your own terminal (it asks you to type their count; an agent cannot do it for you):

```
~/.pitboard/bin/pitboard uninstall --apply --delete-asks-and-log
```

**On Windows, at a terminal of your own**, no shell runs `~/.pitboard/bin/pitboard`: Python runs Pit Board's own copy in its home. These are the lines above, and `version` and `page`, in the form each shell reads. Each sets `PYTHON_MANAGER_AUTOMATIC_INSTALL` to 0 before Python starts, in Command Prompt by the `set` line first, in the same window: with python.org's install manager and no Python installed yet, a `python` or `python3` line installs a Python by itself, even where its file is missing or it names none. `$HOME` and `%USERPROFILE%` are your own folder. With `PITBOARD_HOME` set, that folder stands in place of `.pitboard` there. Where Python is not `python` on your PATH, put its full path in place of `python`. If a line answers "Python was not found", that `python` is the Microsoft Store's stand-in for Python, not Python itself: put the full path of your real `python.exe` in place of `python`. To find that path, run `$env:PYTHON_MANAGER_AUTOMATIC_INSTALL='0'; py -0p` in PowerShell: it lists each Python that `py` knows, with its full path. Where there is no `py`, run `(Get-Command python -All).Source` there: it lists each `python` on your PATH with its full path, and the one in a `WindowsApps` folder is the one that may be only the stand-in (seen on Windows 11 with Python 3.13 and no `py`).

In PowerShell:

```
$env:PYTHON_MANAGER_AUTOMATIC_INSTALL='0'; python -I "$HOME\.pitboard\pitboard\launch.py" uninstall
$env:PYTHON_MANAGER_AUTOMATIC_INSTALL='0'; python -I "$HOME\.pitboard\pitboard\launch.py" uninstall --apply
$env:PYTHON_MANAGER_AUTOMATIC_INSTALL='0'; python -I "$HOME\.pitboard\pitboard\launch.py" uninstall --apply --delete-asks-and-log
$env:PYTHON_MANAGER_AUTOMATIC_INSTALL='0'; python -I "$HOME\.pitboard\pitboard\launch.py" version
$env:PYTHON_MANAGER_AUTOMATIC_INSTALL='0'; python -I "$HOME\.pitboard\pitboard\launch.py" page
```

In Command Prompt:

```
set PYTHON_MANAGER_AUTOMATIC_INSTALL=0
python -I "%USERPROFILE%\.pitboard\pitboard\launch.py" uninstall
python -I "%USERPROFILE%\.pitboard\pitboard\launch.py" uninstall --apply
python -I "%USERPROFILE%\.pitboard\pitboard\launch.py" uninstall --apply --delete-asks-and-log
python -I "%USERPROFILE%\.pitboard\pitboard\launch.py" version
python -I "%USERPROFILE%\.pitboard\pitboard\launch.py" page
```

In PowerShell and Command Prompt, Pit Board takes an ask's words (a title, a suggested answer, a step, an answer, a reason, a note) only on standard input, with `--words -` and one `name: value` line each, never as arguments: Windows PowerShell changes their double quotes on the way to Python, and Pit Board cannot tell. When it refuses them it prints the whole form to type, with `$OutputEncoding` set to UTF-8 first and a check line that shows whether the words came through whole. `--words FILE` reads the same lines from a UTF-8 file. In Git Bash, `pitboard` takes them as typed.

**After Claude Code's own `claude plugin uninstall`**, Pit Board's code is gone from the plugin list, but your status line setting and your Pit Board home stay. The status line then shows `Pit Board was removed by Claude Code · run ~/.pitboard/bin/pitboard uninstall`, and that one command takes the rest off; it needs no plugin. On Windows the status line shows, after `Pit Board was removed by Claude Code`, the line for PowerShell (`· run in PowerShell:` and the line, whole) where the whole message fits the status line's width, else `Pit Board's uninstall step: see its README, Windows`: those are the lines under **On Windows, at a terminal of your own** above.

Claude Code itself leaves two things of its own after its `plugin uninstall`: a folder of Pit Board's code in its plugin cache, which it marks `.orphaned_at`, and, with `plugin marketplace remove`, `enabledPlugins` and `extraKnownMarketplaces` as empty entries in your settings file (seen with Claude Code 2.1.336 on Windows, 2026-12-07). They are Claude Code's; Pit Board's uninstall does not change them.

**A home set up before 0.1.3** has no uninstall of its own until a session on 0.1.3 or newer starts in it. Such a home is on Linux and macOS only, since setup came to Windows in 0.1.6, and the line below is for them. If the plugin is already gone, this line puts back your own status line (the command the wrapper recorded) and keeps the value of every other setting and the file's mode. It writes the file anew, so the file's layout may change:

```
python3 -c 'import json,os; h=os.environ.get("PITBOARD_HOME") or os.path.expanduser("~/.pitboard"); w=os.path.join(h,"statusline.sh"); p=os.path.expanduser("~/.claude/settings.json"); s=json.load(open(p)); m="# pitboard-original-command: "; c=[json.loads(l[len(m):]) for l in open(w) if l.startswith(m)] if (s.get("statusLine") or {}).get("command")==w else None; c is None or (s["statusLine"].update(command=c[0]) if c and c[0] else s.pop("statusLine")); c is None or json.dump(s,os.fdopen(os.open(p+".tmp",os.O_WRONLY|os.O_CREAT|os.O_EXCL,os.stat(p).st_mode&0o777),"w"),indent=2); c is None or (os.chmod(p+".tmp",os.stat(p).st_mode&0o777),os.replace(p+".tmp",p))'
```

What is left is Pit Board's home: the folder `~/.pitboard`, or the folder `PITBOARD_HOME` names, which may hold other things of yours. Deleting it is yours to do, after you have looked inside it. From 0.1.3, `pitboard uninstall` removes what Pit Board made there.

## What 0.1.6 does not do yet

Each line is something this version does today, and when that is wrong. The fix is due in the version named.

- Uninstall on an account where Claude Code is gone takes Pit Board's own files off by its record; Claude Code's plugin entry and cache stay, and the line names what to do the day Claude Code comes back. Seen on Linux, not yet on a Mac (no version named yet).
- Setup run from a clone, with the plugin not installed, ends with "Done", and the commands then do not run. Install the plugin first (0.1.7, P63).
- The status line and each hook start more slowly than in 0.1.4: measured once on one Linux machine, the status line started about 17% and the session hook about 23% slower, as the code compiled at each start grew (planned, no release named yet).
- On one shared machine where a team keeps another list for you, lanes were seen sending your steps to that list over a shared board and recording no ask (no version named yet).
- Pit Board reads Claude Code's default config folder, `~/.claude`. Where `CLAUDE_CONFIG_DIR` names another one, setup, for the whole account and for one folder, refuses with nothing changed, and uninstall leaves the plugin's entry in Claude Code's list, with the line to run yourself (no version named yet).
- Where Pit Board's own copy of `leave.py` in its home (`~/.pitboard/pitboard/leave.py`) is damaged, `pitboard uninstall` ends in a Python error, the plan and `--apply` alike, with nothing changed. How to finish from there: #210 (0.1.7, P129). Seen in made homes with a stand-in for Claude Code's own command, not on a real one.
- A clone of the tag `v0.1.3` fails one test of its own suite, the release check: five promises built and tested in 0.1.3 (P67, P68, P72, P73, P75) had no proven line in the record when the tag was made. The code is the tested code. Their proofs, taken after the tag on the tag's own code, are written in `PROMISES.json` on `main`.
- If you change a folder's status line setting by hand to a wrapper in another Pit Board home, uninstall can finish and say nothing of Pit Board is here while that setting still runs (0.1.7, P133).
- If only `PITBOARD_HOME` led to a Pit Board home, uninstall run without that variable says `nothing of Pit Board is here` while that home is still there: run it again with the variable set as you had it (0.1.7, P133).
- The words before one folder's uninstall count the plugin's install for that folder as something setup made, also where you had installed it there yourself; that install is taken off too (0.1.7, P165).
- Where `lanes.json` in Pit Board's home cannot be written at a session's end, Pit Board's log names the wrong cause, `the lane's lock could not be opened`; nothing is taken out then (0.1.7, P227).
- On Linux and macOS, if other accounts could read your `~/.claude/settings.json` before setup (mode 644, for example) and you closed it after setup, uninstall opens it again: it gives the file its old mode back and says only `put back byte for byte`. The backup setup keeps beside it, `settings.json.bak-DATE`, stays as open as the file was. A settings file can hold keys. After an uninstall, close them all with `chmod 600 ~/.claude/settings.json*`. In 0.1.5 too; seen on Linux (0.1.7, issue #506).
- Each hook and each redraw of the status line starts one python3 more than it needs (planned, no release named yet).
- On some Windows computers the status line says `Pit Board: not read this time` at every redraw and never shows the count: there the count takes longer than the 1 second the status line waits. Seen on one Windows 11 desktop with 6 cores, where it took 1.26 to 1.35 seconds. A computer that is busy shows the same line until it is quiet again: on a Windows 10 laptop with 2 cores, kept fully busy, the count took about 2 seconds. To see your asks there, in Git Bash: `~/.pitboard/bin/pitboard list --all-lanes` (0.1.7, P86).
- On Windows, setup with `--minimal` writes the status line segment: a wrapper in Python, `statusline.py` in Pit Board's home, set as one line that Git Bash and PowerShell read alike (issue #261). Where it cannot name a Python both shells can run, it stops and changes nothing. The setting names `statusline.cmd` beside the wrapper, which runs it; when no Python starts at a redraw (no python on the status line's PATH, only Windows' Store alias, or the Python setup named since removed), the status line says "Pit Board could not start: no Python to run its status line" in place of nothing (issue #295). Where the path of Pit Board's home holds a character Windows' shells do not read alike (`&`, `^`, `'`, or a space that has no short form), setup writes the line it wrote before, without `statusline.cmd`, and says so: with no Python at a redraw, the status line shows nothing in this folder; to have the line, set `PITBOARD_HOME` to a folder whose path holds only letters, digits and `. _ -`, then run setup once more. The `statusline.cmd` line was run in Git Bash, Windows PowerShell, PowerShell 7 and Command Prompt on a Windows 11 laptop on 2026-12-06; the status line has not yet been seen in Claude Code on Windows. `setup --folder` on Windows refuses in its own words, and setup without `--minimal` says this release has `--minimal` only. Without the segment, `pitboard add`, `board` and `answer` were seen to work on 2026-12-05 in a test account on a Windows 11 laptop, run from a folder of its own (Python 3.14). The session-start hook was seen to run as a program on CI's Windows runner (Python 3.9 and 3.13); no hook, `pb` typed in a session among them, has yet been seen in a Claude Code session on Windows. They need a real Python there (the version above), run as `python3` or `python` on the PATH: the hooks and `pitboard` try `python3`, then `python`, and never `py`, the Python launcher. The `python3` and `python` app aliases that Windows has from the Microsoft Store are not one. With only those, the hooks cannot start Pit Board and Windows' own "Python was not found" text shows in their place, and setup says so; install Python from python.org (in its full installer, tick "Add python.exe to PATH", which is off by default), then start Claude Code again.
- On Windows, setup refuses a Pit Board home whose path holds `"`, `$`, `` ` `` or a control character: the status line setting cannot hold it. It names the character and says "Nothing changed." before it writes anything, and gives no line to run. To set up, set `PITBOARD_HOME` to a folder whose path holds none of them, then run setup once more. Seen in the project's CI on Windows, 2026-12-06.
- On Windows, three of setup's stops have not been seen: where the account's settings file is a link and the folder of the file it leads to cannot be written because of its permissions, or that file is another account's; and where it leads into a folder Pit Board is set up in whose record cannot be read because of its permissions. Their tests make these on Linux and macOS only (no version named yet).
- On Windows, setup does not read who owns the folders and files that decide what Pit Board runs (your settings file, Pit Board's installed copy, and the folders above them), so it never names one that another account owns, as it does on Linux and macOS: its plan says once that it reads no access list and does not say whether another account can write there. A folder another account owns has not been made on Windows to see this (issue #425, planned, no release named yet).
- On Windows with no Python on the PATH, the session start shows `exec: python: not found` in red; Pit Board records nothing there until Python is installed. 0.1.7 says it in one plain line.
- On Windows, a `claude.cmd` under `Program Files (x86)` is refused although it was not seen to fail: Pit Board hands its PowerShell line instead, and nothing is lost (no version named yet).
- On Windows, if you change the status line setting by hand to name Pit Board's `statusline.cmd` by a path from `~`, uninstall says nothing of that setting and takes the file away, so the setting names a file that is gone: take the setting out by hand. Read in code, not seen (0.1.7, P271).
- On Windows, the step for a Pit Board home this account cannot read has not been seen: it is read in code. Where your account has the backup privilege (an elevated PowerShell, an ssh login), Windows lets it look into a folder whatever its access list says, so that state is not met there (P315).
- On Windows, the words an uninstall that stopped part way gives for the `bin` folder it keeps have not been seen: it is read in code that the step it hands runs Python on the home's `launch.py` and `leave.py`, never `bin/pitboard`, so `bin` is not said to be needed by that step (to be seen by 0.1.7, P319).
- On Windows, a file of the stable copy that Windows marks read-only is tried again at each session start and written to the hook log, but not yet told to you: clear the read-only flag on the three files (`bin/pitboard`, `pitboard/leave.py` and `pitboard/launch.py` in Pit Board's home), or reinstall (0.1.7, P317).
- On Windows, if a file in Pit Board's home is made read-only, each session start can leave a .refresh-* folder there, holding a copy of that file; uninstall names them and stops. Make the file writable and run uninstall again; cured in 0.1.7. (2026-12-18)
- On Windows, Pit Board's page and its uninstall words may treat a junction inside Pit Board's own folder as its own: the page of your asks can be written into the folder a junction named `views` leads to, and where no version of Pit Board runs, uninstall can say that nothing left in its home is yours. Neither deletes anything. Before you delete that folder, look where any junction in it leads (0.1.7).
- On Windows, a Pit Board home first made from an elevated window by 0.1.5 stays closed to your ordinary windows. To open it, run `icacls "%USERPROFILE%\.pitboard" /reset /t /c` in an elevated Command Prompt, or run uninstall from an elevated window (issue #487).
- Not yet seen on Windows 10: the python.org installer road (seen on Windows 11, 2026-12-18); due at the next Windows 10 machine with a desktop session, by 2026-12-26.
- The count's link to the page of your asks is read in code and tested, not yet seen on Linux (due 0.1.8, P332).
- If you give `--lane` or `PITBOARD_LANE` a key this computer does not know, one mistyped letter for example, `pitboard board` says that nothing waits on you, and `list` and `export` print nothing, though the lane you meant may have open asks. `pitboard lanes` shows the keys this computer knows; `pitboard list --all-lanes` shows every lane's open asks (0.1.7, P337).
- An answer you give with `pitboard ok`, `no` or `answer` at another terminal is recorded, but the agent that asked is not told: type the answer in that agent's own session, or tell that agent to run `pitboard show A12` (0.1.7, P338).
- If a lane's log cannot be opened, `pitboard add` and `pitboard ok` record nothing and end with `unexpected error`, and the board still shows the asks it last knew, without saying so. `pitboard version` says how many logs could not be read and `pitboard list --all-lanes` names the lane; its log is `lanes/LANE.jsonl` in Pit Board's home: make that file readable and writable for your account again, then run the command again (0.1.7, P126).
- If a lane's log is cut short, by a crash or another program, the asks it lost are not named, and the next ask can get a number that was already given out. No command shows this today (0.1.7, P127).
- If `pitboard/launch.py` in Pit Board's home is empty, `pitboard add` run from that home prints nothing and records nothing, yet ends as if it had worked: an ask that was recorded always prints its ID (0.1.7, P129).
- If Pit Board's status line wrapper is empty or damaged, setup writes a new one without your own status line and does not say so. Your own line is still in the backup setup made, `~/.claude/settings.json.bak-DATE`, and `pitboard uninstall --apply` puts it back (0.1.7, P130).

## Report a problem

Open an issue at https://github.com/TheWindstorm/windstorm-pit-board/issues. Put in it what you ran, what it printed and its exit code, your system and its version, your Python version (`python3 --version` on Linux and macOS; `$env:PYTHON_MANAGER_AUTOMATIC_INSTALL='0'; python --version` on Windows, in PowerShell), your Claude Code version (`claude --version`) and Pit Board's (`pitboard version`). Issues are public: leave out keys, paths to keys, and names you would not post.

## Built for

Claude Code (hooks, status line, skills). Not seen by us: Pit Board with any other agent. An agent that is not a Claude Code session reads `skills/pit-board/SKILL.md` in this repository before it records its first ask: the rules it follows are there, and only Claude Code loads that file by itself.

## Read the plan

[DNA-STRAND-MASTER-PLAN.md](DNA-STRAND-MASTER-PLAN.md): the full blueprint, from the event format to the milestones, written so that any builder can follow it exactly.

## Sibling

[Windstorm Pit Stop](https://github.com/TheWindstorm/windstorm-pit-stop): a context optimizer for Claude Code.

## License

Apache License 2.0. See [LICENSE](LICENSE) and [NOTICE](NOTICE). Made by The Windstorm; not made or endorsed by Anthropic.
