"""P248 (G18.3): where Claude Code's program is not on the PATH, uninstall's plan says what --apply does.

Seen 2026-12-09 in the suite's copy of a stock machine's world (claude at ~/.local/bin, not on the PATH, an install
still listed): the plan said "would go" for the plugin, with a bare `claude plugin uninstall` line, and "would go" for
Pit Board's home; --apply then kept both, ended 11 and handed the line naming claude by its place. The plan looked for
claude only to name it, and took one that is not on the PATH for one that runs.

Here the plan looks for claude as --apply does: each row the plan says would go, --apply says went; each row the plan
says is kept, --apply keeps; both end with the same code and hand the same line, last."""
import os
import re

import pytest

from test_g18_3_p236_the_plugin_cache_on_every_road import CLAUDE_LINE, KINDS, _kept_world
from test_g18_3_p247_one_line_finishes_where_claude_code_orphans_its_folder import _bash, _listed


def _rows(said):
    """(state, what) for each census row; the plan's "would go" read as --apply's "gone"."""
    rows = []
    for ln in said.splitlines():
        m = re.match(r"^  (gone|would go|kept): (.*?)(?: \(.*)?$", ln)
        if m:
            rows.append(("gone" if m.group(1) == "would go" else m.group(1), m.group(2)))
    return rows


@pytest.mark.skipif(os.name == "nt", reason="Windows: each shell's form is typed on the test laptop (W1); bash here")
@pytest.mark.parametrize("kind", KINDS)
def test_G18_3_P248_where_claude_is_off_the_path_the_plan_says_what_apply_does(tmp_path, monkeypatch, kind):
    home, v, pb, env, settings, before = _kept_world(tmp_path, monkeypatch, kind)
    now = settings.read_bytes()
    code_plan, plan = _bash(f"{v}/bin/pitboard uninstall", env)
    assert pb.is_dir() and _listed(home) and settings.read_bytes() == now, plan           # the plan changed nothing
    code, said = _bash(f"{v}/bin/pitboard uninstall --apply", env)
    assert _rows(plan) == _rows(said), (plan, said)
    assert code_plan == code, (plan, said)
    last = [ln for ln in (plan.rstrip().splitlines()[-1], said.rstrip().splitlines()[-1])]
    assert re.match(CLAUDE_LINE, last[0]) and last[0] == last[1], (plan, said)
    assert "would go: plugin" not in plan, plan
