"""P129 (#210, G6.3): each exit code has one meaning, the same in the plan's G6.3, in cli.py's own list, and in the code
that ends with it.

The maintainer's ruling, 2026-12-20: 9 stays update-only; a damaged copy of Pit Board's own code in its home ends 12
(nothing ran), and an uninstall that stopped part way, after it began, ends 13 (a second run is safe), never 11 (a read
that could not be made, and nothing deleted). So a code is said by its name where it is made, and the name's number is
the plan's.
"""
import os
import re

from pitboard import cli, launch, leave

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _read(*rel):
    with open(os.path.join(ROOT, *rel), encoding="utf-8") as f:
        return f.read()


def plan_codes():
    """G6.3's list in the plan: [(code, meaning)] in the order written."""
    line = next(ln for ln in _read("DNA-STRAND-MASTER-PLAN.md").splitlines() if ln.startswith("**G6.3 Exit codes.**"))
    body = line.split("**G6.3 Exit codes.**", 1)[1].strip().rstrip(".")
    return [(int(m.group(1)), m.group(2).strip()) for m in re.finditer(r"`(\d+)` ([^·]+)", body)]


def docstring_codes():
    """cli.py's own list (its docstring): [(code, meaning)]."""
    text = " ".join(cli.__doc__.split())
    body = text.split("Exit codes (G6.3):", 1)[1].split(".", 1)[0]
    return [(int(m.group(1)), m.group(2).strip()) for m in re.finditer(r"(\d+) ([^,]+)", body)]


def test_G6_3_P129_each_exit_code_has_one_meaning_in_the_plan_and_in_cli_py():
    plan = plan_codes()
    assert [c for c, _ in plan] == list(range(15)), plan                  # each once, 0 to 14, none skipped
    meaning = dict(plan)
    assert meaning[9].startswith("update failed (update only"), meaning[9]
    assert meaning[11].startswith("uninstall incomplete"), meaning[11]
    assert meaning[12].startswith("Pit Board's own code in its home is damaged: nothing ran"), meaning[12]
    assert meaning[13].startswith("uninstall stopped part way"), meaning[13]
    assert meaning[14].startswith("the lane's log could not be read or written"), meaning[14]       # P126
    own = docstring_codes()
    assert [c for c, _ in own] == list(range(15)), own
    faults = [f"{c}: cli.py says {m!r}, the plan {meaning[c]!r}" for c, m in own
              if not meaning[c].lower().startswith(m.lower())]
    assert not faults, "\n".join(faults)


def test_G6_3_P129_the_code_that_ends_with_a_code_names_it_with_the_plans_number(monkeypatch):
    assert leave.INCOMPLETE == 11 and leave.BUSY == 7 and leave.USAGE == 2
    assert launch.STOPPED_PART_WAY == 13 and cli.LOG_UNWRITTEN == 14
    assert re.search(r"^DAMAGED = 12$", _read("bin", "pitboard"), re.M), "bin/pitboard's damaged code is not 12"
    monkeypatch.setattr(launch, "_found", lambda: (3, 8, 18))
    assert launch.floor_refusal(["add"])[0] == 10                         # G21.15's code, made in one place
    # a literal 9, or 11 to 16, where a run ends would be a second meaning, or a number the plan does not hold
    ends = re.compile(r"(?:\breturn\s+|\bexit\(\s*|^\s*exit\s+|\bFail\(\s*)(9|1[1-6])\b")  # 15, 16: held
    faults = []
    for rel in [("bin", "pitboard")] + [("pitboard", n) for n in sorted(os.listdir(os.path.join(ROOT, "pitboard")))
                                         if n.endswith(".py")]:
        for i, ln in enumerate(_read(*rel).splitlines(), 1):
            if ends.search(ln.split("#", 1)[0]):
                faults.append(f"{'/'.join(rel)}:{i}: {ln.strip()}")
    assert not faults, "\n".join(faults)


def test_G6_3_P129_15_and_16_are_held_for_check_in_0_1_8():
    """The ruling of 2026-12-21: `pitboard check` (0.1.8) ends 15 RED and 16 could not read. Both are held now, in the
    plan and in cli.py's list, so that no cure of 0.1.7 gives either one another meaning (the line above reads every
    place a run ends)."""
    held = "15 RED and 16 could not read, for `pitboard check` in 0.1.8"
    plan = next(ln for ln in _read("DNA-STRAND-MASTER-PLAN.md").splitlines() if ln.startswith("**G6.3 Exit codes.**"))
    assert "Held, so that nothing else takes them: " + held in plan, plan
    assert "Held, so that nothing else takes them: 15 and 16, for `pitboard check` in 0.1.8 (RED; could not read)" \
        in " ".join(cli.__doc__.split()), cli.__doc__
    assert 15 not in dict(plan_codes()) and 16 not in dict(docstring_codes())
