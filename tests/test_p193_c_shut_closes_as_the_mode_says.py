"""P193 (C): the suite's own helper for a file or a folder this account cannot use (conftest.shut). A mode closes it on
Linux and macOS; on Windows a mode closes nothing, so an access list does, and a test that decides a delete or a
put-back runs there in a world that is really closed. Held here on every system: what each mode closes is closed, what
it leaves open is open, nothing in it is changed, and it opens again whole. Where a Windows account goes past the
access list, shut() skips by name ("the world was not made"), so a test that passes was in the world it names."""
import os

import pytest

from conftest import IS_ROOT, shut, still_shut

NOT_ROOT = pytest.mark.skipif(IS_ROOT, reason="root goes past every mode")


@pytest.fixture
def made(tmp_path):
    top = tmp_path / "top"
    (top / "deep").mkdir(parents=True)
    (top / "a.txt").write_bytes(b"mine\n")
    (top / "deep" / "b.txt").write_bytes(b"mine too\n")
    return top


def whole(top):
    assert sorted(os.listdir(top)) == ["a.txt", "deep"] and os.listdir(top / "deep") == ["b.txt"]
    assert (top / "a.txt").read_bytes() == b"mine\n" and (top / "deep" / "b.txt").read_bytes() == b"mine too\n"
    (top / "new.txt").write_bytes(b"")                      # and it can be written and cleared again
    os.remove(top / "new.txt")
    os.rename(top / "a.txt", top / "c.txt")
    os.rename(top / "c.txt", top / "a.txt")


@NOT_ROOT
def test_P193_C_a_file_that_is_shut_can_be_looked_at_and_not_read(made):
    f = made / "a.txt"
    opened = shut(f)
    with pytest.raises(PermissionError):
        f.read_bytes()
    assert os.stat(f).st_size == 5 and still_shut(f)
    opened()
    assert not still_shut(f)
    whole(made)


@NOT_ROOT
@pytest.mark.parametrize("mode", [0, 0o600], ids=["000", "600"])
def test_P193_C_nothing_in_a_folder_that_is_shut_can_be_looked_at(made, mode):
    opened = shut(made, mode)
    assert os.path.isdir(made)                              # the folder itself still answers
    for p in (made / "a.txt", made / "deep", made / "deep" / "b.txt"):
        with pytest.raises(PermissionError):
            os.lstat(p)
    for f in (made / "a.txt", made / "deep" / "b.txt"):
        with pytest.raises(PermissionError):
            f.read_bytes()
    opened()
    whole(made)


@NOT_ROOT
def test_P193_C_a_folder_that_can_be_entered_and_not_listed_answers_for_a_name(made):
    opened = shut(made, 0o300)
    with pytest.raises(PermissionError):
        os.listdir(made)
    assert (made / "a.txt").read_bytes() == b"mine\n" and os.listdir(made / "deep") == ["b.txt"]
    opened()
    whole(made)


@NOT_ROOT
@pytest.mark.parametrize("mode", [0o500, 0o555], ids=["500", "555"])
def test_P193_C_a_folder_shut_to_writing_is_read_and_neither_filled_nor_emptied(made, mode):
    opened = shut(made, mode)
    assert sorted(os.listdir(made)) == ["a.txt", "deep"] and (made / "a.txt").read_bytes() == b"mine\n"
    for change in (lambda: (made / "new.txt").write_bytes(b""), lambda: os.mkdir(made / "new"),
                   lambda: os.remove(made / "a.txt"), lambda: os.rename(made / "a.txt", made / "c.txt")):
        with pytest.raises(PermissionError):
            change()
    opened()
    whole(made)
