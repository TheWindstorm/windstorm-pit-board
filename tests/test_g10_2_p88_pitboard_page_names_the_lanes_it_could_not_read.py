"""P88, P23 (G10.2): `pitboard page`, having written the page, names in its own lines the lanes it could not read, as
the page itself does, so that a person who reads only the terminal knows the page is short of them.

Read in the code of the build for 0.1.5: the page named them; the command's own lines said only where the page is."""
import json

from test_g21_4_p23_the_lists_and_the_pages_reads import A, B, NOT_ROOT, ask, home, lane_of, run, shut_log  # noqa: F401


@NOT_ROOT
def test_G10_2_P88_pitboard_page_names_the_lane_it_could_not_read(home):
    a, b = lane_of(A), lane_of(B)
    ask(a, "First ask?")
    ask(b, "Second ask?")
    shut_log(home, b)
    code, out, err = run("page")
    flat = " ".join(out.split())
    assert code == 0, (out, err)
    assert "1 lane could not be read: Beta. Its asks are not on the page." in flat, out
    assert "Alpha" not in flat, out
    code, out, err = run("page", "--json")
    assert code == 0 and json.loads(out)["data"]["unread"] == [b], out


def test_G10_2_P88_pitboard_page_says_nothing_of_the_kind_when_every_lane_was_read(home):
    a, b = lane_of(A), lane_of(B)
    ask(a, "First ask?")
    ask(b, "Second ask?")
    code, out, err = run("page")
    assert code == 0 and "could not be read" not in out, (out, err)


@NOT_ROOT
def test_G10_2_P88_pitboard_page_names_what_its_own_write_read_never_a_second_read(home, monkeypatch):
    """The lane is shut at the page's read and open again right after it: the command's line names it as the page
    does, from that one read; the lanes are not read a second time."""
    from pitboard import page
    from test_g21_4_p23_the_lists_and_the_pages_reads import page_text, reopen
    a, b = lane_of(A), lane_of(B)
    ask(a, "First ask?")
    ask(b, "Second ask?")
    shut_log(home, b)
    real, calls = page.collect, []

    def collect(cfg):
        calls.append(1)
        got = real(cfg)
        reopen(home)                                                    # read: the lane is open again after it
        return got
    monkeypatch.setattr(page, "collect", collect)
    code, out, err = run("page")
    assert code == 0, (out, err)
    assert "1 lane could not be read" in page_text(home)[2]
    assert "1 lane could not be read: Beta. Its asks are not on the page." in " ".join(out.split()), out
    assert len(calls) == 1, f"the lanes were read {len(calls)} times"
