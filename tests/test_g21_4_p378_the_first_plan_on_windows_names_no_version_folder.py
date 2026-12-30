"""P378 (G21.4): on Windows no line of the first setup's plan names the version folder the plan runs from.

Seen 2026-12-23 on a Windows 10 laptop: before there was a home, the plan gave the command that prints the page's
address by the version folder, which Claude Code removes after an update. Linux and macOS: P68's test reads that plan.
"""
import json
import os
import shutil
import subprocess
import sys

import pytest

from conftest import NO_CLAUDE_PATH, ROOT
from scratch import scratch_env
from pitboard import __version__


@pytest.mark.skipif(os.name != "nt", reason="Windows' form of the command; P68's test reads the plan elsewhere")
def test_G21_4_P378_no_line_of_the_first_plan_on_windows_names_the_version_folder(tmp_path):
    home = tmp_path / "home"
    ver = home / ".claude" / "plugins" / "cache" / "thewindstorm" / "windstorm-pit-board" / __version__
    shutil.copytree(ROOT, ver, ignore=shutil.ignore_patterns(".git", "tests", "__pycache__", "report.xml"))
    (home / ".claude" / "plugins" / "installed_plugins.json").write_text(json.dumps({"version": 2, "plugins": {
        "windstorm-pit-board@thewindstorm": [{"scope": "user", "version": __version__, "installPath": str(ver)}]}}))
    path = os.path.dirname(sys.executable) + os.pathsep + NO_CLAUDE_PATH      # else the plan says no Python is there
    env = scratch_env({"HOME": str(home), "USERPROFILE": str(home), "PATH": path, "PYTHONUTF8": "1",
                       "PITBOARD_MACHINE": "studio-1", "COLUMNS": "400"})
    copy, faults = str(home / ".pitboard" / "pitboard" / "launch.py").lower(), []
    for argv, there in ((["setup", "--minimal"], False), (["setup", "--minimal", "--apply"], False),
                        (["setup", "--minimal"], True)):
        r = subprocess.run([sys.executable, "-I", str(ver / "pitboard" / "launch.py"), *argv], env=env,
                           stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", timeout=60)
        said = (r.stdout + r.stderr).lower()
        if r.returncode != 0 or os.path.join("plugins", "cache") in said or copy not in said:
            faults.append(f"{argv}: exit {r.returncode}\n{r.stdout}{r.stderr}")
        if ("(it works once setup has run with --apply)" in " ".join(said.split())) is there:
            faults.append(f"{argv}: home there {there}, and the line on --apply is wrong:\n{r.stdout}")
    assert not faults, "\n".join(faults)
