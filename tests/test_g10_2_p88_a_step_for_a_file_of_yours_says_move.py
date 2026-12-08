"""P88 (G10.2): where Pit Board finds beside its page an entry it does not know as its own (a file of the person's, or
a page write that was cut), the step it gives for it says MOVE and never delete: in `pitboard page` and in the
uninstall line that keeps the page's folder for it.

Read in the code of the build for 0.1.5: both steps offered deleting what may be the person's own file."""
import os
import re

from test_g10_2_p88_the_count_is_a_door import A, home, lane_of, run, uninstall  # noqa: F401  the same homes

REMOVE = re.compile(r"\b(delete|remove|rm|erase|unlink)\b", re.I)


def test_G10_2_P88_a_step_for_an_entry_beside_the_page_says_move_never_delete(home):
    a = lane_of(A)
    run("add", "--lane", a, "--title", "First ask?", "--suggested", "yes")
    views = os.path.join(str(home), "views")
    mine = os.path.join(views, "notes.txt")
    with open(mine, "w") as f:
        f.write("the person's own\n")
    os.utime(mine, (1, 1))
    said = " ".join(run("page").split())
    step = said[said.index("Next step:"):]
    assert "then move it somewhere else." in step and not REMOVE.search(step), said
    _, plan = uninstall(home, apply=False)
    kept = [r for r in plan if r.startswith("kept") and "views" in r]
    assert kept and "look inside, then move what is yours somewhere else" in kept[0], plan
    assert not REMOVE.search(kept[0].split("page write that was cut)", 1)[1]), kept[0]
    assert open(mine).read() == "the person's own\n"
