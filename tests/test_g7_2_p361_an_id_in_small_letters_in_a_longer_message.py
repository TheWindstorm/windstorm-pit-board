"""P361 (G7.2, step 4): an ask's ID typed in small letters inside a longer message is seen.

Read 2026-12-22 while P282 was built: "ok a3" alone is read as an answer, but "ok a3 go ahead", which is no whole
answer, got the agent no word of A3, though "ok A3 go ahead" did.
"""
import pytest

from test_g7_2_p83_whose_message import HINT, hook, home, lane_log, last_log, not_typed, peer  # noqa: F401  A1 to A3 open
from conftest import before_windows_lines


@pytest.mark.parametrize("text, ids", [("ok a3 go ahead", ["A3"]), ("yes to a1, and A3 too, a1 first", ["A1", "A3"])])
def test_G7_2_P361_an_id_in_small_letters_in_a_longer_message_is_seen(home, text, ids):  # noqa: F811
    before = lane_log()
    said = hook("user-prompt-submit", prompt=text)
    assert before_windows_lines(said) == HINT.format(", ".join(ids)), said
    assert last_log(home) == "mentions " + ",".join(ids) and lane_log() == before
    who = "came from another session, not from the operator"                         # P83: whose message, in the same way
    assert hook("user-prompt-submit", prompt=peer(text)) == not_typed(who, *ids)


def test_G7_2_P361_what_is_no_whole_id_of_an_open_ask_is_not_seen(home):  # noqa: F811
    for text in ("a banana3, ba3, a3b, a03 and a9", "the commit a3f1", "a_3, a-3"):
        assert hook("user-prompt-submit", prompt=text) == "", text
