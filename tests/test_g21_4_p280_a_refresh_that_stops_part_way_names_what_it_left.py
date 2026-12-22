"""P280 (G21.4): a refresh of the stable copy that stops after it replaced some of its files, and cannot put them back,
says which files are new and which are not, keeps the old form of each new one, and the next start finishes the copy.

Read 2026-12-13: the log line said "left the copy as it was" with one file replaced. P314 puts the files back; where
that is refused too, its line named the files that stayed new, but their old forms went with the refresh's own folder:
no backup was kept, and the line did not say what comes next."""
import os

from pitboard import stablecopy as SC
from test_g21_4_p23_the_stable_copys_reads import DONE, OLD_LEAVE, READ_ONLY_RELS, V, world  # noqa: F401 - its made home

MORE = b"# an earlier release's launcher\n"


def half(w, monkeypatch, backup_too=False):
    """bin/pitboard replaced, leave.py refused, bin/pitboard's put-back refused: (the line, the old bin/pitboard)."""
    pb = w.fresh(leave=OLD_LEAVE, marker=b"0.1.5\n")
    with open(pb / "bin" / "pitboard", "ab") as f:
        f.write(MORE)
    old, real = (pb / "bin" / "pitboard").read_bytes(), os.replace
    binp, leave = str(pb / "bin" / "pitboard"), str(pb / "pitboard" / "leave.py")

    def replace(src, dst, *a, **k):
        if str(dst) == leave or str(dst) == binp and str(src).endswith(".old") or backup_too and str(dst) == binp + ".prev":
            raise PermissionError(13, "Access is denied (a stand-in for a file held open)", str(dst))
        return real(src, dst, *a, **k)
    with monkeypatch.context() as m:
        m.setattr(os, "replace", replace)
        got = w.go()
    new = {r: (w.ver / r).read_bytes() for r in READ_ONLY_RELS}                  # the control: the copy is really mixed
    assert [(pb / r).read_bytes() == new[r] for r in READ_ONLY_RELS] == [True, False, False], got
    return pb, got, old, new


def test_G21_4_P280_a_refresh_cut_part_way_names_its_files_keeps_their_backup_and_the_next_start_finishes(world, monkeypatch):  # noqa: F811
    pb, got, old, new = half(world, monkeypatch)
    assert "left the copy as it was" not in got, got
    assert f"now {V}'s, as they could not be put back: bin/pitboard (PermissionError)" in got, got
    assert "not replaced: pitboard/leave.py, pitboard/launch.py" in got, got
    assert "the old form of each replaced file is kept beside it as .prev" in got, got
    assert got.endswith("the next session start tries again"), got
    assert (pb / "bin" / "pitboard.prev").read_bytes() == old                    # what the line says is so
    assert world.go() == DONE.format("0.1.5")                                    # the next start
    assert {r: (pb / r).read_bytes() for r in READ_ONLY_RELS} == new
    assert (pb / "bin" / "pitboard.prev").read_bytes() == old                    # and the backup is still the old one


def test_G21_4_P280_a_backup_that_could_not_be_kept_is_never_said_to_be_kept(world, monkeypatch):  # noqa: F811
    pb, got, old, new = half(world, monkeypatch, backup_too=True)
    assert "is kept beside it" not in got, got
    assert "the old form could not be kept: bin/pitboard (PermissionError)" in got, got
    assert not (pb / "bin" / "pitboard.prev").exists()
