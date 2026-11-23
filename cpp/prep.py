#!/usr/bin/env python3
"""Chuyển JSON đề (GET /api/game/config, có trường "agents") sang dạng text cho solver C++.

    python3 tools/prep.py problems/q1_match28.json > problems/q1_match28.txt
"""
import json
import sys


def main():
    obj = json.load(open(sys.argv[1], encoding="utf-8"))
    m = obj["map"]
    out = [f"{m['height']} {m['width']}"]
    out += [" ".join(map(str, row)) for row in m["cells"]]
    out.append(str(len(obj["spots"])))
    out += [f"{s['pos']} {s['brand']} {s['stocks']}" for s in obj["spots"]]
    agents = obj.get("agents")
    if agents is None:  # dạng /game/init: teams[0].agents
        agents = obj["teams"][0]["agents"]
    out.append(str(len(agents)))
    out.append(" ".join(map(str, agents)))
    out.append(str(obj["fuelLimits"]))
    out.append(str(len(obj["daySteps"])))
    out.append(" ".join(map(str, obj["daySteps"])))
    out.append(f"{obj.get('players', 1)} {obj['busyThreshold']} {obj['jammedThreshold']}")
    secs = obj.get("daySeconds") or [30] * len(obj["daySteps"])
    out.append(" ".join(str(int(x)) for x in secs))
    out.append(str(int(obj.get("agent_selection_time_limit", 30))))
    print("\n".join(out))


if __name__ == "__main__":
    main()
