"""P86 (G10.3): the code Pit Board compiled is never written through a link in its home into a folder of the person's.
P86's own test makes a symbolic link and is not run on Windows; here the link is a junction, which every account there
can make."""
import pytest

from conftest import junction, still_leads
from test_g10_3_p86_the_compiled_code_is_kept import tree  # noqa: F401 - the fixture


@pytest.mark.parametrize("place", ["update", "update/generation-shown"])
def test_G10_3_P86_nothing_is_written_through_a_junction_and_what_is_there_stays(tree, place):  # noqa: F811
    away = tree.tmp / "away"
    away.mkdir()
    (away / "compiled-key").write_bytes(b"the person's own\n")            # a name Pit Board writes as well
    at = tree.pb / place
    at.parent.mkdir(exist_ok=True)
    junction(away, at)
    for argv in (("status",), ("hook", "session-start"), ("status",)):
        tree.run(*argv)
    assert [p.name for p in away.iterdir()] == ["compiled-key"] and still_leads(at, away)
    assert (away / "compiled-key").read_bytes() == b"the person's own\n"
