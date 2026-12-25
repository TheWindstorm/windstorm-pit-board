"""P441 (G11.1): `pitboard list --all-lanes` is a list a person can read: what to do first, at most ten asks, then one line.

Seen 2026-12-24 on one computer with 93 running sessions: the list of every lane had 202 open asks on 429 lines, each cut
short and led by codes, and the operator said of it that they could not make sense of it.

Worlds: more than ten that could stand first; none; one that says what it stops with a far date beside one due today; a
date gone by; two weeks old; two asks nearly the same; a session that is closed; a hand, a decision, a question; a
title longer than the screen; the whole list by --all, --sort and --json; a lane that cannot be read under the first list.
"""
import io
import json
import os
from datetime import datetime, timedelta, timezone

import pytest

from pitboard import cli, contract, hooks, lane, leave, render, store, timefmt

ET = timezone(timedelta(hours=-5), "EST")          # a fixed offset, shown as ET: reads the same with no zone list
NOW = datetime(2026, 12, 24, 13, 5, tzinfo=timezone.utc)                                # Thu 8:05 AM ET
NAMES = {"web-shop": "Web Shop", "night-batch": "Night Batch"}


REST = ["1 more can wait. All of them in a browser: pitboard page",
        "One line for each, here: pitboard list --all-lanes --sort stopped"]


def stamp(**ago):
    return contract.ts_of(NOW - timedelta(**ago))


def ask(ref, title, lane_key="web-shop", kind="question", severity="blocking", due=None, asked=2, **more):
    """An open ask: `due` in hours from now, `asked` in hours ago."""
    return dict({"ask": ref, "uid": lane_key + ref, "lane": lane_key, "title": title, "kind": kind, "severity": severity,
                 "status": "open", "deadline": None if due is None else stamp(hours=-due), "asked_at": stamp(hours=asked),
                 "stops": "", "suggested": ""}, **more)


def first(asks, width=100, **kw):
    top, text = render.first_list(asks, NAMES, ET, leave.typed, NOW, width=width, **kw)
    assert max(render.cols(ln) for ln in text.splitlines()) <= width, text
    return [a["ask"] for a in top], text


def test_G11_1_P441_an_ask_stands_in_full_words_with_what_it_stops_the_answer_and_who_asked():
    a = ask("A7", "May I renew the certificate of the shop's own address before it runs out tonight?", due=12, asked=30,
            stops="nobody can pay after 9:00 PM", suggested="yes, for one year")
    ids, text = first([a, ask("A8", "Which blue?", severity="can-wait")])
    assert ids == ["A7"]
    assert text.splitlines() == [
        "2 asks open. Now 8:05 AM ET Thu.",
        "To answer, in that session: ok A1, no A1, or your own words. Did it yourself: done A1.",
        "",
        "1.  Answer: May I renew the certificate of the shop's own address before it runs out tonight?",
        "    Due: today 8:05 PM ET, in 12 h",
        "    Stops: nobody can pay after 9:00 PM",
        "    Suggested: yes, for one year",
        "    Asked by: Web Shop, A7",
        "",
        *REST], text
    narrow = first([a], width=40)[1]
    assert "…" not in narrow and a["title"] in " ".join(narrow.split()), narrow


def test_G11_1_P441_ten_at_most_and_one_line_counts_the_rest():
    many = [ask(f"A{i}", f"Number {i}?", asked=i) for i in range(1, 26)]
    ids, text = first(many)
    assert len(ids) == render.FIRST_MOST == 10 and ids[0] == "A25"                        # the longest wait first
    assert text.startswith("25 asks open.") and text.splitlines()[-2].startswith("15 more stop work too.")
    assert len(text.splitlines()) < 45, text


def test_G11_1_P441_what_stops_something_comes_first_and_what_can_wait_never_stands_over_it():
    ids, _ = first([ask("A1", "Due today, stops nothing?", due=3, severity="can-wait"),
                    ask("A2", "Plain and blocking?"),
                    ask("A3", "Stops the release?", due=24 * 9, stops="the release"),
                    ask("A4", "Can wait, no date?", severity="can-wait")])
    assert ids == ["A3", "A1", "A2"]


def test_G11_1_P441_past_its_date_or_two_weeks_old_is_counted_and_not_at_the_top():
    ids, text = first([ask("A1", "Its date is gone?", due=-5, stops="the release"),
                       ask("A2", "Asked long ago?", asked=24 * 15, stops="the release"),
                       ask("A3", "Asked long ago, due tomorrow?", asked=24 * 15, due=24)])
    assert ids == ["A3"] and "2 more are open: 1 is past its date, 1 is older than two weeks." in text, text
    assert "can wait" not in text, text


def last(asks):
    """The line that counts what the first list does not show, without the ways to all of them."""
    return first(asks, width=400)[1].splitlines()[-2].split(" All of them in a browser: ")[0]


def pressing(n, start=0, **more):
    return [ask(f"A{start + i}", f"Number {start + i}?", asked=i, **more) for i in range(1, n + 1)]


def test_G11_1_P441_what_stops_work_beyond_the_first_ten_is_never_said_to_wait():
    assert last(pressing(15) + [ask("B1", "Which blue?", severity="can-wait")]) == \
        "6 more are open: 5 stop work too, 1 can wait."
    assert last(pressing(11)) == "1 more stops work too."
    assert last(pressing(10, stops="the release") + pressing(2, 20, severity="can-wait", due=30)) == \
        "2 more are due within two days."


def test_G11_1_P441_an_ask_past_its_date_is_counted_as_that_whatever_it_stops():
    late = [ask("B1", "One?", due=-5), ask("B2", "Two?", due=-5, severity="can-wait"),
            ask("B3", "Three?", due=-5, asked=24 * 20, severity="urgent")]
    assert last(pressing(1) + late) == "3 more are past their date."
    assert last(pressing(1) + late[:1] + [ask("B4", "Four?", severity="can-wait")]) == \
        "2 more are open: 1 is past its date, 1 can wait."


def test_G11_1_P441_an_old_ask_that_still_stops_work_is_counted_as_that_and_an_old_one_that_can_wait_waits():
    old = [ask(f"B{i}", f"Old {i}?", asked=24 * 15) for i in range(4)]
    assert last(pressing(1) + old) == "4 more are older than two weeks."
    assert last(pressing(1) + old[:1] + [ask("C1", "Which blue?", asked=24 * 15, severity="can-wait")]) == \
        "2 more are open: 1 is older than two weeks, 1 can wait."


def test_G11_1_P441_every_kind_at_once_adds_up_to_what_is_not_shown():
    asks = (pressing(15) + pressing(3, 20, due=-1) + pressing(3, 30, severity="can-wait")
            + [ask(f"D{i}", f"Old {i}?", asked=24 * 15) for i in range(4)])
    assert last(asks) == ("15 more are open: 5 stop work too, 3 are past their date, 4 are older than two weeks, 3 can wait.")
    assert len(first(asks)[0]) == 10


def test_G11_1_P441_with_nothing_new_that_presses_it_does_not_say_that_nothing_stops_work():
    for a, count in ((ask("A1", "Pay?", due=-5, stops="the release"), "1 more is past its date."),
                     (ask("A1", "Pay?", asked=24 * 15, stops="the release"), "1 more is older than two weeks.")):
        ids, text = first([a])
        assert ids == [] and text.splitlines()[1] == \
            "Nothing new stops work now, and nothing new is due within two days.", text
        assert text.splitlines()[2].startswith(count + " All of them in a browser: "), text


def test_G11_1_P441_two_asks_that_are_nearly_the_same_stand_side_by_side():
    ids, _ = first([ask("A1", "May I restart the billing server tonight?", asked=9),
                    ask("A2", "Which colour?", asked=8),
                    ask("A3", "Restart the billing server tonight, please?", "night-batch", asked=7)])
    assert ids == ["A1", "A3", "A2"]


def test_G11_1_P441_each_kind_says_what_is_wanted_and_a_closed_session_is_said():
    where = {"cwd": os.path.join(os.sep, "work", "old-shop")}
    ids, text = first([ask("A1", "YOUR HAND: Plug in the disk", kind="hand", asked=9), ask("A2", "Ship it?", kind="decision", asked=8),
                       ask("A3", "Which one?", "gone-lane", asked=7, where=where, session_id="s1")],
                      closed={"gone-lane"})
    said = text.splitlines()
    assert "1.  Do: Plug in the disk" in said and "2.  Yes or no: Ship it?" in said and "3.  Answer: Which one?" in said
    assert "    Asked by: a session that is closed (folder old-shop), A3" in said, text
    assert "    See it: pitboard show A3 --lane gone-lane" in said, text
    never = first([ask("A3", "Which one?", "gone-lane")], closed={"gone-lane"})[1]          # put there from a terminal
    assert "Asked by: gone-lane, A3" in never and "closed" not in never, never
    assert "Asked by: Web Shop, A4, held for Docs Site" in first([ask("A4", "Raise it?", held_for="Docs Site")])[1]


def test_G11_1_P441_a_choice_shows_its_numbered_options_and_how_one_is_taken():
    text = first([ask("A3", "Which hall?", options=["the river one", "the station one"], suggested="the river one")])[1]
    assert text.splitlines()[3:9] == [
        "1.  Answer: Which hall?", "      1. (recommended) the river one", "      2. the station one", "      or your own words",
        "    Type the number after its ID: A3 2", "    Asked by: Web Shop, A3"], text


def test_G11_1_P441_when_nothing_presses_it_says_so_and_counts():
    ids, text = first([ask("A1", "Which blue?", severity="can-wait")])
    assert ids == [] and text.splitlines() == [
        "1 ask open. Now 8:05 AM ET Thu.", "Nothing stops work now, and nothing is due within two days.",
        *REST], text


# ---------------------------------------------------------------- the command itself

@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("PITBOARD_HOME", str(tmp_path / "pb"))
    monkeypatch.setenv("PITBOARD_MACHINE", "studio-1")
    monkeypatch.setenv("PITBOARD_TZ", "America/New_York")
    monkeypatch.setenv("COLUMNS", "100")
    monkeypatch.setenv("NO_COLOR", "1")
    for k in ("PITBOARD_LANE", "TMUX_PANE", "CLAUDE_ENV_FILE", "CLAUDE_CONFIG_DIR", "CLAUDE_CODE_SESSION_ID"):
        monkeypatch.delenv(k, raising=False)
    store.ensure_home()
    for sid, (key, name) in zip(("d1", "d2"), NAMES.items()):
        lane.resolve("00000000-0000-4000-8000-0000000000" + sid, name)
        for i in range(1, 9):
            run("add", "--lane", key, "--title", f"Number {i} of {name}?", "--suggested", "yes", "--severity",
                "blocking" if i < 7 else "can-wait")


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    code = cli.main(list(argv), stdout=out, stderr=err)
    assert code == 0, (argv, out.getvalue(), err.getvalue())
    return out.getvalue()


def test_G11_1_P441_the_command_prints_the_first_ten_and_the_whole_list_is_one_step_away(home):
    said = run("list", "--all-lanes")
    assert said.startswith("16 asks open. Now ") and said.count("Asked by: ") == 10 and "6 more are open: 2 stop work too, 4 can wait." in " ".join(said.split()), said
    assert "--all-lanes --sort stopped" in " ".join(said.split()), said
    for whole in (("--sort", "stopped"), ("--sort", "deadline"), ("--all",)):
        got = run("list", "--all-lanes", *whole)
        assert "Asked by" not in got and sum(got.count(f"{n} ") for n in NAMES.values()) >= 16, (whole, got)
    assert len(json.loads(run("list", "--all-lanes", "--json"))["asks"]) == 16                  # a program gets them all


def test_G11_1_P441_a_lane_that_could_not_be_read_is_still_named_under_the_first_list(home, monkeypatch):
    real = store.peek_state
    monkeypatch.setattr(store, "peek_state", lambda key, *a, **k: (_ for _ in ()).throw(OSError("shut"))
                        if key == "night-batch" else real(key, *a, **k))
    said = run("list", "--all-lanes")
    assert said.startswith("8 asks open.") and "1 lane could not be read: night-batch" in said, said


def test_G11_1_P441_what_it_stops_is_cut_at_a_whole_word_and_the_agent_is_told(home):
    long = "opening the Vault to anyone, and the new sync key for Windy Word on every phone"
    for words, kept in ((long, "opening the Vault to anyone…"), ("restarting the big billing server that every single shop uses today",
                        "restarting the big billing server that every single shop…")):
        run("add", "--lane", "web-shop", "--title", "Go?", "--suggested", "yes", "--stops", words)
        a = list(store.all_asks("web-shop").values())[-1]
        assert a["stops"] == kept and len(kept) <= 60, a["stops"]


def test_G11_1_P441_an_ok_for_something_only_a_person_can_do_tells_the_agent_it_may_be_done(home):
    run("add", "--lane", "web-shop", "--title", "Sign in once", "--kind", "hand", "--step", "Sign in", "--yours", "login")
    sid = "00000000-0000-4000-8000-0000000000d1"
    out = hooks.user_prompt_submit({"session_id": sid, "prompt": "ok A9", "session_title": "Web Shop"}, store.config())
    said = out["hookSpecificOutput"]["additionalContext"]
    assert "they may mean that it is done" in said and "pitboard answer A9 --by operator" in said, said
    assert store.all_asks("web-shop") and not any(a["status"] != "open" for a in store.all_asks("web-shop").values())
