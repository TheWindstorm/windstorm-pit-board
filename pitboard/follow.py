"""P442 (G3.4): a session stands under the name a person gave it, and its own waiting asks come along.

A session gets its lane at first sight. Where it recorded there and a person then gives it another name, P299 left it
where it was, so its lane's asks and its own stood apart. Here it goes to its name's lane with the asks it asked or
last touched. An ask keeps its uid, its words, its answer and the hour it was first asked. It is written in the new lane
before it is closed in the old one: cut off in between it shows twice, never not at all, and the next prompt ends it.
"""
from . import contract, lane, store


def due(row):
    """The key this session's given name asks for, where P299 kept it under the first one; else None."""
    stays = row.get("stays") if isinstance(row, dict) else None
    if not isinstance(stays, dict) or stays.get("why") != "recorded":
        return None
    want = stays.get("key")
    return want if isinstance(want, str) and contract.LANE_KEY.match(want) and want != row.get("lane") else None


def _own(key, sid):
    """The asks of the lane that wait and that this session asked, or was the last to touch."""
    events, bad = store.read_log(key)
    asks, _ = contract.fold(events)
    last = {}
    for e in sorted((e for e in events if contract.is_valid(e)), key=lambda e: (e["ts"], e["event_id"])):
        last[e["uid"]] = e["session_id"]
    return [a for a in asks.values() if a["status"] in store.LIVE and sid in (a["session_id"], last.get(a["uid"]))]


def _event(etype, a, key, ask, name, cfg, sid, data, by="hook"):
    return contract.make_event(etype, uid=a["uid"], ask=ask, lane=key, lane_name=name, machine=cfg["machine"],
                               session_id=sid, by=by, data=data)


FIELDS = ("title", "detail", "why", "suggested", "steps", "deadline", "stopped", "stops", "yours", "held_for",
          "options")


def _bring(asks, old, new, name, cfg, sid):
    """Writes the asks in the new lane; {uid: its number there}. One that was there before is opened again as it was."""
    numbers = {}

    def build(view):
        out, top = [], max(view.max_ask, view.given)
        for a in sorted(asks, key=lambda a: contract.ask_number(a["ask"])):
            there = view.asks.get(a["uid"])
            if there and there["status"] in store.LIVE:                       # cut off last time: it is here already
                numbers[a["uid"]] = there["ask"]
                continue
            data = {k: a[k] for k in FIELDS if a.get(k)}
            if there:
                ask = there["ask"]
                out.append(_event("reopened", a, new, ask, name, cfg, sid, {"reason": f"back from lane {old}"}))
                out.append(_event("updated", a, new, ask, name, cfg, sid, dict(data, severity=a["severity"])))
            else:
                n = contract.ask_number(a["ask"])
                top = n if n > top else top + 1                               # its own number where that is still free
                ask = f"A{top}"
                data.update(kind=a["kind"], severity=a["severity"], source=a.get("source") or "agent",
                            where=a.get("where") or {}, first_asked=a["asked_at"])
                if ask != a["ask"]:
                    data["was"] = a["ask"]
                out.append(_event("asked", a, new, ask, name, cfg, a["session_id"], data, by="agent"))
            if a["status"] == "answered":
                out.append(_event("answered", a, new, ask, name, cfg, sid,
                                  dict({"answer": a["answer"], "via": a["answered_via"]},
                                       **({"option": a["option"]} if a.get("option") else {})), by=a["answered_by"]))
            numbers[a["uid"]] = ask
        return out

    store.append(new, build, lock_timeout=store.LOCK_WAIT_HOOK, cfg=cfg, full=True)
    return numbers


def follow(sid, cfg):
    """Takes the session to its name's lane: (the new key, the lines for the agent), or None where nothing is due."""
    row = lane.read_map().get(sid)
    new = due(row)
    if not new:
        return None
    old = row["lane"]
    name = row["stays"].get("name") or row.get("lane_name") or new
    asks = _own(old, sid)
    numbers = _bring(asks, old, new, name, cfg, sid) if asks else {}
    if asks:
        def close(view):
            return [_event("withdrawn", a, old, a["ask"], name, cfg, sid,
                           {"reason": f"moved to lane {new} as {numbers[a['uid']]}"})
                    for a in asks if (view.asks.get(a["uid"]) or {}).get("status") in store.LIVE]
        store.append(old, close, lock_timeout=store.LOCK_WAIT_HOOK, cfg=cfg, full=True)
    lane.moved(sid, old, new)
    line = f'Pit Board: this session is now lane "{name}" (key {new}), as its name says; before it was {old}.'
    if asks:
        line += " Its asks came along: " + "; ".join(
            (f"{a['ask']} is now {numbers[a['uid']]}" if a["ask"] != numbers[a["uid"]] else f"{a['ask']} keeps its number")
            + f' ("{a["title"]}")' for a in asks) + ". Use these numbers from now on."
    return new, [line]
# P417: the last line of follow.py.
