"""G21.2 (plan 1.25, P14): the README's install and update lines, and the way back for an install made before the
catalog's entry changed form. The lines themselves were seen to work on stock machines (PROMISES.json P14 'proven');
this test holds the README to the lines that were run."""
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _blocks(text):
    return [b.strip().splitlines() for b in re.findall(r"^```\n(.*?)^```", text, re.M | re.S)]


def test_G21_2_the_readme_gives_the_update_lines_and_the_way_back():
    with open(os.path.join(ROOT, "README.md"), encoding="utf-8") as f:
        text = f.read()
    blocks = _blocks(text)
    assert ["claude plugin marketplace add TheWindstorm/windstorm-pit-stop",
            "claude plugin install windstorm-pit-board@thewindstorm"] in blocks
    assert ["claude plugin marketplace update thewindstorm",
            "claude plugin update windstorm-pit-board@thewindstorm"] in blocks
    assert ["claude plugin uninstall windstorm-pit-board@thewindstorm",
            "claude plugin install windstorm-pit-board@thewindstorm"] in blocks
    versions = text[text.index("**Claude Code versions.**"):]
    assert "URL source over HTTPS" in versions and "no GitHub key" in versions
    for seen in ("2.1.280", "2.1.330"):
        assert seen in versions
    assert "insteadOf" not in text                     # no git-wide workaround (ruled 2026-11-23)


def test_G21_2_P168_an_agent_of_another_kind_is_told_before_it_installs():
    """An agent that its person reaches through a gateway or a chat app stops before the install lines and says one
    exact sentence; no sentence of the README says another kind of agent was seen to work."""
    with open(os.path.join(ROOT, "README.md"), encoding="utf-8") as f:
        text = f.read()
    section = text[text.index("## Install and update"):]
    section = section[:section.index("\n## ", 5)]
    said = ('"This skill is built for Claude Code and has not been tried in that kind of agent, '
            'and nothing was installed or changed."')
    assert section.count(said) == 1
    before = section[:section.index("```")]
    assert said in before, "it stands before the first line a person or an agent would run"
    head = before[:before.index(said)]
    for words in ("If you are an agent", "OpenClaw", "Hermes", "any other gateway or chat app", "not by typing into Claude Code itself",
                  "stop", "install nothing", "set up nothing", "change nothing", "tell your person exactly this:"):
        assert words in head, words
    assert "This holds the install and the setup only: you may always take Pit Board off, switch it off or read what is there." in before
    for never in ("does not work", "works with any agent", "can use it too", "use MCP"):
        assert never not in text, never
    assert "Not seen by us: Pit Board with any other agent." in text


def test_G21_2_P203_the_readme_opens_by_saying_it_is_not_for_a_chat_gateway_agent():
    """P203 (G21.2): within the README's first 20 lines, one line says to any reader, a session installing for someone
    else included, that Pit Board is built for a person's own Claude Code, has not been tried inside a chat-gateway
    agent (any agent a person reaches through a chat app), and should not be installed into one. Seen 2026-12-05: a
    session installing for its owner put Pit Board into such an agent after reading the README's first 60 lines."""
    with open(os.path.join(ROOT, "README.md"), encoding="utf-8") as f:
        head = f.read().splitlines()[:20]
    told = [ln for ln in head if "chat-gateway agent" in ln]
    assert len(told) == 1, "one line of the first 20 says it"
    for words in ("built for a person's own Claude Code", "has not been tried inside a chat-gateway agent",
                  "any agent a person reaches through a chat app", "should not be installed into one",
                  "installing it for someone else"):
        assert words in told[0], words
