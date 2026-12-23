"""G21.11, P120: the release's kept copy of its own uninstall (tests/fixtures/releases/<version>/leave.py) is the
product file of that version, byte for byte; so is its launcher (P363). 0.1.5's copy was saved before its last rows changed leave.py, and no test
saw the two drift apart: a later version's home would have been read by a copy that never shipped."""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_G21_11_the_kept_copy_of_this_version_equals_its_product_file():
    with open(os.path.join(ROOT, ".claude-plugin", "plugin.json"), encoding="utf-8") as f:
        version = json.load(f)["version"]
    for name in ("leave.py", "launch.py"):             # P363: the launcher too, for every later version's own test
        kept = os.path.join(ROOT, "tests", "fixtures", "releases", version, name)
        if not os.path.isfile(kept):
            continue                                   # not saved yet: the release step saves it
        with open(kept, "rb") as a, open(os.path.join(ROOT, "pitboard", name), "rb") as b:
            assert a.read() == b.read(), (f"{kept} is not this version's pitboard/{name}: save it again from the final "
                                          "head, and its sum in SUMS of test_g18_3_p120 or test_g21_4_p363")
