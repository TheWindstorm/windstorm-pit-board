"""P219 (G2.3): the lane-busy stop of a command that records says that nothing was recorded and gives the one next
step: run the same command again.

Seen 2026-12-06 in the code: the stop said only "Another Pit Board command is writing this lane's log now; the next
run waits for it again." Nothing said the ask was not recorded, and the next step was named only as "the next run".

Every command that records is run here while another process keeps the lane's lock, all at once so the waits overlap,
and each stop is read whole. The holder, the lane and the helpers are P218's (one of each).
"""
import os
import subprocess

from test_g3_5_p218_a_command_that_cannot_take_the_lane_says_so import (  # noqa: F401 (world is a fixture)
    BOUND, Holder, _cmd, log_bytes, world)

AGAIN = "Run the same command again: it waits for the other command again."
RECORDS = {  # each command that records: its words, and what it says it did not do
    "add": (("add", "--title", "Ship it today?", "--suggested", "yes"), "NOT recorded: your ask."),
    "update": (("update", "A1", "--title", "Which region first, eu or us?"), "NOT recorded: your change to A1."),
    "answer": (("answer", "A1", "--answer", "eu"), "NOT recorded: your answer to A1."),
    "ok": (("ok", "A1"), "NOT recorded: your answer to A1."),
    "no": (("no", "A1"), "NOT recorded: your answer to A1."),
    "done": (("done", "A1", "--note", "shipped"), "NOT marked done: A1."),
    "withdraw": (("withdraw", "A1", "--reason", "not needed"), "NOT withdrawn: A1."),
    "reopen": (("reopen", "A1", "--reason", "asked again"), "NOT reopened: A1."),
}


def test_G2_3_P219_the_lane_busy_stop_says_nothing_was_recorded_and_the_one_next_step(world):
    log = log_bytes(world)
    holder = Holder(world, os.path.join(str(world["tmp"]), "never"))
    try:
        procs = {n: subprocess.Popen(_cmd(*argv), env=world["env"], cwd=str(world["tmp"]), stdin=subprocess.DEVNULL,
                                     stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8")
                 for n, (argv, _) in RECORDS.items()}
        said = {n: p.communicate(timeout=BOUND) for n, p in procs.items()}
        got = {n: (procs[n].returncode,) + s for n, s in said.items()}
    finally:
        holder.end()
    wrong = {n: g for n, g in got.items()
             if g != (7, "", f"pitboard: lane busy: {world['key']}\n{RECORDS[n][1]}\n{AGAIN}\n")}
    assert not wrong, wrong
    assert log_bytes(world) == log, "the lane's log changed though every stop said nothing was recorded"
