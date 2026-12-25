"""P165 (G18.1, G18.3): the line for the person before a folder's uninstall tells apart what setup made in that folder
and a plugin install that was there before it, and says that the second is taken off too. What is taken off does not
change.

Seen 2026-12-01 and read again 2026-12-20 in the code of 0.1.5 and of 0.1.6's head: the line counts the plugin's
install for the folder as a part of what setup changed there, also where the person had installed it by hand before
setup ran. The folder's record has said which it was since 0.1.5 (`installed_before`); a record from before that does
not say, and the line says that."""
import json

import pytest

from test_g18_1_folder_setup_undo_keeps_an_install_it_did_not_make import (  # noqa: F401 - the fixture
    installed, installed_before, lane, run)
from pitboard import folder as F
from pitboard import leave as L

SETUPS = "what setup changed in that folder (the plugin's install for it and the folder's status line setting)"
FOUND = "the plugin's install for that folder was there before setup, and it is taken off too"
NOT_SAID = "the plugin's install for that folder is taken off too: its record does not say whether setup made it"


def words(lane):
    """The block the person reads before the folder's uninstall changes anything, from the census of its plan."""
    census = L.Census()
    L.folder_undo(str(lane), census=census, apply=False)
    return " ".join(L.must_hear(census, str(lane)))


@pytest.mark.parametrize("before", [True, False], ids=["installed before setup", "installed by setup"])
def test_G18_1_P165_the_words_before_a_folders_uninstall_tell_apart_an_install_setup_found(lane, tmp_path, before):
    if before:
        installed_before(lane, tmp_path)
    assert run("setup", "--folder", str(lane), "--apply")[0] == 0
    said = words(lane)
    if before:
        assert FOUND in said and SETUPS not in said, said
        assert "the folder's status line setting" in said, said
    else:
        assert SETUPS in said and FOUND not in said and NOT_SAID not in said, said
    code, out = run("uninstall", "--folder", str(lane), "--apply")
    assert code == 0 and not installed(lane), out            # not held: what is taken off does not change
    out = " ".join(out.split())                              # an agent runs it with no terminal: the block is printed
    assert (FOUND if before else SETUPS) in out and NOT_SAID not in out, out      # last, with the record gone by then


def test_G18_1_P165_a_record_that_does_not_say_is_said_as_that(lane, tmp_path):
    installed_before(lane, tmp_path)
    assert run("setup", "--folder", str(lane), "--apply")[0] == 0
    rec = lane / ".claude" / F.RECORD
    r = json.loads(rec.read_text())
    del r["installed_before"]                                # a record written before 0.1.5
    rec.write_text(json.dumps(r, indent=1) + "\n")
    said = words(lane)
    assert NOT_SAID in said and SETUPS not in said and FOUND not in said, said
