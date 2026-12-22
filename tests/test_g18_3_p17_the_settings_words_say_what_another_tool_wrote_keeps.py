"""P17 (G18.3), its words about the settings file, read on 2026-12-09 against a stock machine: Pit Board's setup wrote
the person's one-line settings file in its own layout, Claude Code's own install then wrote its key into it, and the
uninstall took Pit Board's entry out and put the person's value back; the file kept Claude Code's key and the layout
setup gave it. The README said the file "goes back byte for byte when you have not changed it since", and the plan
that "nothing else in the file was changed by Pit Board": neither was true there. Each text that says how the file
comes back now says what is kept (P249, filed: setup writing in the person's own layout)."""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TRUE = ("the file keeps that tool's keys and the layout Pit Board's setup gave it")
FALSE = ("when you have not changed it since", "nothing else in the file was changed by Pit Board",
         "the settings file as before setup")


def _read(name):
    with open(os.path.join(ROOT, name), encoding="utf-8") as f:
        return " ".join(f.read().split())


def test_G18_3_P17_each_text_on_how_the_settings_file_comes_back_says_what_another_tool_wrote_keeps():
    texts = {n: _read(n) for n in ("README.md", "DNA-STRAND-MASTER-PLAN.md")}
    rows = {r["id"]: r for r in json.loads(_read("PROMISES.json"))["rows"]}
    texts["P247's proof"] = rows["P247"]["proof_needed"]
    for name, text in texts.items():
        assert not [f for f in FALSE if f in text], name
    for name in ("README.md", "DNA-STRAND-MASTER-PLAN.md"):
        assert TRUE in texts[name], name
    assert "Pit Board's own entry is taken out and your own value is put back" in texts["README.md"]
    assert "nothing else in a settings file changed by Pit Board" in rows["P249"]["seen"]   # P17's words, closed there
