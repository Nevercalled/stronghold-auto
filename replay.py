"""File-only replay. No device module, live transport or input coordinates."""
import argparse
from queue import Empty, Queue
from threading import Thread
from lineups import candidates, lock_route
from growth import project
from formation import FormationReplay
from replay_checkpoint import read_prefix, replay_prefix, write_prefix
from settlement import summarize
from collections import Counter
from contextlib import contextmanager
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parent


def token(value):
    if not isinstance(value, str) or not value:
        raise ValueError("expected nonempty text")
    return value.encode("utf8").hex()


def flag(value):
    if type(value) is not bool:
        raise ValueError("expected boolean")
    return int(value)


def number(value):
    if type(value) is not int:
        raise ValueError("expected integer")
    return value


def scores(forecast, core):
    return [number(forecast["danger"]), number(forecast["margin"]),
            *(number(forecast["layers"][tag]) for tag in core)]


OPERATIONS = ("refresh", "freeze", "upgrade")


def observed_amount(value):
    return value if type(value) is int and value >= 0 else -1


def shop_forecasts(frame, config, route):
    baseline = frame.get("baseline")
    if not route or not baseline or frame["page"] != "shop" or frame.get("own") is not True:
        return None, []
    core = config["plan"]["core"]
    offers = candidates(frame, route)
    for action in OPERATIONS:
        option = frame.get("economy", {}).get(action, {})
        if option.get("legal") is True and observed_amount(option.get("duration_ms")) > 0:
            offers.append((action, option))
    if (route["route"] == "open" or "current_layers" in frame or "windows" in baseline
            or any("windows" in f for _, f in offers)):
        def feasible_projection(forecast):
            projection = project(frame, core, forecast)
            if not projection or not config.get("integrated"):
                return projection
            layout = config["layouts"].get(frame.get("board", {}).get("layout"))
            if not layout:
                return None
            banned = set(config["plan"].get("banned", []))
            rosters = [forecast["final_deployed"]]
            rosters.extend(w["deployed"] for w in forecast["windows"] if w["phase"] != "defense")
            if any(len(team) > layout["capacity"] or banned.intersection(team) for team in rosters):
                return None
            return projection

        base = feasible_projection(baseline)
        if base is None:
            return None, []
        baseline = dict(baseline, **base)
        offers = [(i, dict(f, **projection)) for i, f in offers
                  if (projection := feasible_projection(f)) is not None
                  and projection["schedule"] == base["schedule"]]

    def complete(f):
        return (observed_amount(f.get("danger")) >= 0 and type(f.get("margin")) is int
                and isinstance(f.get("layers"), dict)
                and all(observed_amount(f["layers"].get(tag)) >= 0 for tag in core))

    if not complete(baseline):
        return None, []
    return baseline, [(i, f) for i, f in offers if complete(f)
                      and (not frame.get("_defense_only") or f["danger"] < baseline["danger"])
                      and observed_amount(f.get("extra_cost", 0)) >= 0
                      and observed_amount(f.get("duration_ms", 0)) >= 0]


def encode(frame, config, route=None):
    page = frame["page"]
    if not page.isascii() or not page.replace("_", "").isalpha():
        raise ValueError("invalid page")
    if config["mode"] not in ("solo", "joint"):
        raise ValueError("invalid mode")
    detail = frame.get("detail", {})
    slots = frame.get("slots", [])
    fields = [number(frame["id"]), token(frame["game"]), config["mode"],
              flag(frame.get("own", False)), page, number(frame.get("round", 0)),
              number(frame.get("revision", -1)), number(frame.get("gold", -1)),
              number(detail.get("slot", -1)), token(detail["name"]) if detail else "?",
              number(detail.get("cost", -1)), number(frame.get("slot_count", 0)),
              flag(frame.get("ready_allowed", False)),
              number(frame.get("remaining_ms", 0)), number(config.get("reserve", 0)),
              number(config["budget_ms"]), len(slots)]
    for card in slots:
        if card is None:
            fields.extend(["?", 0])
        elif card == "empty":
            fields.extend(["-", 0])
        else:
            fields.extend([token(card["name"]), number(card["cost"])])
    targets = [] if route else config.get("targets", [])
    fields.extend([len(targets), *map(token, targets)])
    economy = frame.get("economy", {})
    frozen = frame.get("frozen")
    fields.extend([observed_amount(frame.get("level")), int(frozen) if type(frozen) is bool else -1,
                   observed_amount(frame.get("refresh_budget")), int(frame.get("future_shop") is True)])
    fields.extend(observed_amount(economy.get(action, {}).get("cost")) for action in OPERATIONS)
    baseline, offers = shop_forecasts(frame, config, route)
    if offers:
        core = config["plan"]["core"]
        default = "balanced" if config["mode"] == "joint" else "clear"
        pref = frame.get("preference", config.get("preference", default))
        fields.extend([("clear", "balanced", "growth").index(pref), len(core), len(offers)])
        fields.extend(scores(baseline, core))
        for index, forecast in offers:
            slot, op = (-1, OPERATIONS.index(index)) if isinstance(index, str) else (index, -1)
            fields.extend([slot, op, forecast.get("extra_cost", 0), forecast.get("duration_ms", 0),
                           *scores(forecast, core)])
    else:
        fields.append(-1)
    return " ".join(map(str, fields))


@contextmanager
def decision_stream(config, route=None, *, shop_advice=False):
    command = [str(ROOT / "build/session_probe")]
    if shop_advice:
        command.append("--shop-advice")
    with subprocess.Popen(command, stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE, encoding="ascii") as process:
        responses = Queue()

        def read_responses():
            try:
                for line in process.stdout:
                    responses.put(line)
            finally:
                responses.put(None)

        reader = Thread(target=read_responses, daemon=True)
        reader.start()
        def step(frame):
            process.stdin.write(encode(frame, config, route) + "\n")
            process.stdin.flush()
            try:
                line = responses.get(timeout=10)
            except Empty as error:
                raise RuntimeError("Decision core did not respond") from error
            if line is None:
                raise RuntimeError("Decision core closed the replay")
            action, reason, slot = line.split()
            result = {"action": action, "reason": reason}
            if slot != "-1":
                result["slot"] = int(slot)
            return result

        try:
            yield step
            process.stdin.close()
            if process.wait(timeout=10):
                raise RuntimeError("Decision core failed")
        finally:
            if process.poll() is None:
                process.kill()
            reader.join(timeout=2)


def combined(frames, config, route):
    planner = FormationReplay(config["layouts"], config)
    selected_trigger = None
    ready = None
    retries = 0
    stopped = False
    with decision_stream(config, route) as step:
        for frame in frames:
            if stopped:
                yield {"action": "wait", "reason": "paused"}
                continue
            identity = (frame["game"], frame.get("round"))
            if (planner.trigger_round and frame.get("own") is True and frame["page"] == "shop"
                    and identity[0] == planner.trigger_round[0] and type(identity[1]) is int
                    and identity[1] > planner.trigger_round[1]):
                planner.triggers.clear()
                planner.trigger_round = None
            board_busy = planner.pending is not None or ready is not None
            parked = (frame["page"] == "shop" and planner.ready_round == identity)
            # A board action owns subsequent observations until verified.
            # Feed neutral observations to the shop core to clear its old snapshot.
            probe = dict(frame, ready_allowed=False)
            combat_started = frame["page"] in ("ready", "battle", "boss") or (
                frame["page"] == "defense" and config["mode"] == "joint")
            if planner.pending is not None or parked or (ready is not None and not combat_started):
                probe = dict(probe, page="unknown")
            elif route and frame["page"] == "shop" and frame.get("own") is True:
                policy = planner.spending_policy(frame)
                if policy == "hold":
                    probe.pop("baseline", None)
                elif policy == "defense":
                    probe["_defense_only"] = True
            result = step(probe)
            action, reason = result["action"], result["reason"]
            if route and action == "select":
                card = frame["slots"][result["slot"]]
                selected_trigger = None
                for window in card["forecast"].get("windows", []):
                    if window["round"] == identity[1] and window["phase"] != "defense":
                        state = window["sources"].get(card["name"])
                        if state:
                            selected_trigger = (card["name"], state)
                            break
            if action == "verified" and reason == "paid" and selected_trigger:
                name, state = selected_trigger
                planner.trigger_round = identity
                planner.triggers[name] = "elite" if state == "精锐" else "normal"
                selected_trigger = None
            if frame["page"] in ("stop", "disconnected", "permission_lost"):
                result = {"action": "pause", "reason": frame["page"]}
            elif frame["page"] == "defense" and config["mode"] == "solo":
                result = {"action": "pause", "reason": "defense_in_solo"}
            elif board_busy and frame["page"] == "settlement":
                result = {"action": "pause", "reason": "settlement_with_unverified_action"}
            elif action in ("pause", "record") or reason in ("ended", "stale_frame"):
                pass
            elif ready is not None:
                if not frame.get("own") or identity[0] != ready[0] or (
                        identity[1] not in (None, 0, ready[1])):
                    result = {"action": "pause", "reason": "ready_context"}
                elif combat_started:
                    ready = None
                    result = {"action": "verified", "reason": "ready"}
                elif frame["page"] == "ready_warning" or retries >= 2:
                    result = {"action": "pause", "reason": "ready_unverified"}
                else:
                    retries += 1
                    result = {"action": "wait", "reason": "ready_resample"}
            elif planner.pending is not None or reason in ("first_frame", "no_plan"):
                if route and reason == "first_frame":
                    planner.previous = None
                result = planner.step(frame)
                if result["action"] == "ready":
                    ready = identity
                    retries = 0
            else:
                planner.previous = None
            stopped = result["action"] == "pause"
            yield result


def record_evidence(event, config, route):
    frame, action = event["observation"], event["action"]
    if route:
        event["route"] = route["route"]
        event["core"] = config["plan"]["core"]
        if action in OPERATIONS:
            option = frame["economy"][action]
            event["cost"] = option["cost"]
            event["remaining"] = frame["gold"] - option["cost"]
            if "windows" in option:
                event["projection"] = project(frame, event["core"], option)
        if action == "select":
            card = frame["slots"][event["slot"]]
            event["target"] = card["name"]
            if "windows" in card["forecast"]:
                event["projection"] = project(frame, event["core"], card["forecast"])
            event["preference"] = frame.get("preference", config.get(
                "preference", "balanced" if config["mode"] == "joint" else "clear"))
    if event["action"] == "record":
        event["settlement"] = summarize(event["observation"],
                                        config.get("plan", {}).get("core", ()), event["reason"])
    return event


def replay(case):
    config, frames = case["config"], case["frames"]
    if case["source"] not in ("synthetic", "annotated"):
        raise ValueError("explicit source required")
    route = lock_route(config) if "plan" in config else None
    if config.get("integrated") is True:
        for frame, result in zip(frames, combined(frames, config, route), strict=True):
            yield record_evidence(dict(source=case["source"], observation=frame, **result), config, route)
        return
    if "layouts" in config:
        planner = FormationReplay(config["layouts"], config)
        for frame in frames:
            yield dict(source=case["source"], observation=frame, **planner.step(frame))
        return
    lines = [encode(f, config, route) for f in frames]
    result = subprocess.run([str(ROOT / "build/session_probe")],
                            input="\n".join(lines), encoding="ascii",
                            capture_output=True, timeout=30, check=True)
    output = result.stdout.splitlines()
    if len(output) != len(frames):
        raise RuntimeError("incomplete replay")
    for frame, line in zip(frames, output):
        action, reason, slot = line.split()
        event = dict(source=case["source"], observation=frame, action=action, reason=reason)
        if slot != "-1":
            event["slot"] = int(slot)
        yield record_evidence(event, config, route)


def screenshots(folder):
    from board_hud import deployment_capacity
    from quick16 import observe
    from vision import inspect_replay
    for path in sorted(folder.glob("*.png")):
        state = observe(path)
        if state["page"] == "unknown":
            state = inspect_replay(path)
        elif state["page"] == "shop":
            remaining = deployment_capacity(path, state)
            state["deployment_remaining"] = remaining if remaining is not None else "unknown"
        yield dict(source="capture", file=path.name, observation=state,
                   action="observe", reason="no_action_metadata")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="case JSON or a PNG directory")
    parser.add_argument("output", type=Path, help="new JSONL file")
    parser.add_argument("--stop-after", type=int, help="end an offline checkpoint at this frame count")
    parser.add_argument("--resume-from", type=Path, help="verify and extend a prior offline checkpoint")
    args = parser.parse_args()
    if args.stop_after is not None or args.resume_from:
        if args.source.is_dir():
            parser.error("checkpoints require a JSON case with ordered observations")
        case = json.loads(args.source.read_text(encoding="utf8"))
        try:
            prefix = read_prefix(args.resume_from, case) if args.resume_from else []
            partial = dict(case, frames=case["frames"][:args.stop_after])
            events = replay_prefix(case, replay(partial), prefix, args.stop_after)
            write_prefix(args.output, case, [*prefix, *events])
        except (ValueError, OSError) as error:
            parser.error(str(error))
        print("verified prefix", len(prefix), "new frames", len(events))
        print("new decisions", dict(Counter(event["action"] for event in events)))
        return
    if args.source.is_dir():
        events = list(screenshots(args.source))
    else:
        events = list(replay(json.loads(args.source.read_text(encoding="utf8"))))
    if not events:
        parser.error("no frames")
    with args.output.open("x", encoding="utf8") as stream:
        for event in events:
            print(json.dumps(event, ensure_ascii=False), file=stream)
    print("frames", len(events))
    print("pages", dict(Counter(e["observation"]["page"] for e in events)))
    print("decisions", dict(Counter(e["action"] for e in events)))


if __name__ == "__main__":
    main()
