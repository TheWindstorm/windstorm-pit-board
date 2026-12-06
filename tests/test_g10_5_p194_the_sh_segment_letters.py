"""P194 (G10.5): the sh segment keeps a session id only when it holds a-z, 0-9 and -, in every locale.

macOS's /bin/sh is bash 3.2, which reads a bracket range such as a-z by the locale's order: under en_US.UTF-8 an id in
upper case passed the line that keeps lower case only (seen on CI's Mac leg and on a Mac mini, 2026-12-05). So the
segment lists its letters and holds no range."""
import os
import re
import shutil
import subprocess

import pytest

from pitboard import setup as S

BRACKET = re.compile(r"\[!?\^?[^\]\s'\"]+\]")          # a bracket of a pattern: no space, no quote inside
RANGE = re.compile(r"[A-Za-z0-9]-[A-Za-z0-9]")


def _sh_lines(home):
    """The sh wrapper's lines that are sh, the cap's own Python left out."""
    return [ln for ln in S.sh_wrapper_text(None, home).splitlines() if not ln.startswith("cap() {")]


def test_G10_5_P194_the_sh_segment_lists_its_letters_and_holds_no_range(tmp_path):
    lines = _sh_lines(str(tmp_path))
    found = [b for ln in lines for b in BRACKET.findall(ln)]
    assert any(b.startswith("[!") for b in found), found      # the id's line is read, so the check has its object
    ranged = [b for b in found if RANGE.search(b)]
    assert ranged == [], ranged


@pytest.mark.skipif(not shutil.which("sh"), reason="the sh segment needs sh")
@pytest.mark.parametrize("locale", ["en_US.UTF-8", "C"])
def test_G10_5_P194_an_upper_case_id_is_kept_in_no_locale(tmp_path, locale):
    """On the Mac leg this is bash 3.2 as sh, where the range kept ABC under en_US.UTF-8."""
    script = "\n".join(["in=$(cat; printf x); in=${in%x}"] + S.segment_read_lines(str(tmp_path))[1:4]
                       + ['printf "%s" "$sid"'])
    cut = tmp_path / "cut.sh"
    cut.write_bytes(script.encode("utf-8"))
    env = dict(os.environ, LC_ALL=locale, LANG=locale)
    for sid, kept in (("ABC", ""), ("aBc-1", ""), ("abc-1", "abc-1")):
        text = '{"session_id":"%s","session_name":"x"}' % sid
        r = subprocess.run(["sh", str(cut)], input=text.encode(), stdout=subprocess.PIPE, env=env, timeout=30)
        assert r.stdout.decode() == kept, (locale, sid, r.stdout)
