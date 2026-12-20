"""AWS Lambda entry points.

  handler       API Gateway (HTTP API) requests under /api/...
  refresh       EventBridge Scheduler, every 10 minutes: pulls the live snowfall forecast
  trip_alert    EventBridge Scheduler, one-time per trip: marks "start back now"
"""

import json
import os
import traceback
from datetime import datetime, timedelta

from . import agent, decision, demo, route
from .forecast import IST, fetch_live
from .store import Store

_store = None


def store() -> Store:
    global _store
    if _store is None:
        _store = Store()
    return _store


def now_for(mode: str, body: dict) -> datetime:
    """Live mode uses the real clock; demo mode uses the replay clock sent by the page."""
    if mode == "demo" and body.get("at"):
        return datetime.fromisoformat(body["at"]).astimezone(IST)
    return datetime.now(IST).replace(second=0, microsecond=0)


# ----------------------------------------------------------- core helpers
def check(mode: str, dest: str, four_by_four: bool, at: datetime, depart: datetime | None = None) -> dict:
    s = store()
    closures, reports, fc = s.closures(mode), s.reports(mode), s.forecast(mode)
    v = decision.decide(dest, depart or at, fc, closures, reports, four_by_four, now=at)
    if v["verdict"] == "no_go" and depart is None:
        # Suggest the furthest place that is still safe today.
        for cp in reversed(route.IDS[1 : route.index(dest)]):
            alt = decision.decide(cp, at, fc, closures, reports, four_by_four, now=at)
            if alt["verdict"] != "no_go":
                v["alternative"] = alt
                break
    return v


def trip_state(mode: str, trip: dict, at: datetime) -> dict:
    """Re-check a trip with everything known at `at`."""
    v = check(mode, trip["dest"], trip["four_by_four"], at, depart=datetime.fromisoformat(trip["depart"]))
    trip["verdict"] = v
    if v["verdict"] == "no_go":
        state, msg = "turn_back", f"⛔ Road problem on your route: {' '.join(v['reasons'])} Don't drive towards it until it clears; wait at a safe, warm spot."
    elif v["leave_dest_by"]:
        leave = datetime.fromisoformat(v["leave_dest_by"])
        left = leave - at
        if left <= timedelta(0):
            state, msg = "leave_now", f"⚠️ Start back now. Be past {v['gate_name']} by {decision.fmt(datetime.fromisoformat(v['back_past_gate_by']))}."
        elif left <= timedelta(minutes=20):
            state, msg = "leave_soon", f"⏰ {int(left.total_seconds() // 60)} minutes left. Leave {v['dest_name']} by {decision.fmt(leave)}."
        else:
            state, msg = "ok", f"🟢 On track. Leave {v['dest_name']} by {decision.fmt(leave)}."
    else:
        state, msg = "ok", "🟢 No turn-back time needed right now."
    if trip.get("last_leave_by") and v.get("leave_dest_by") and v["leave_dest_by"] < trip["last_leave_by"]:
        msg = f"🔔 New update: turn-back time moved earlier to {decision.fmt(datetime.fromisoformat(v['leave_dest_by']))}. " + msg
    trip["state"], trip["message"] = state, msg
    return trip


def award(mode: str, report: dict, tripwires: list[dict]) -> dict:
    s = store()
    scout = s.scout(mode, report["scout"])
    scout["points"] += 10
    scout["reports"] += 1
    badges = set(scout["badges"])
    new = []

    def give(b):
        if b not in badges:
            badges.add(b)
            new.append(b)

    give(f"📍 {route.name(report['checkpoint'])} Scout")
    if report["kind"] == "snowing" and not any(r["kind"] == "snowing" and r["id"] != report["id"] for r in s.reports(mode)):
        give("❄️ First Snow Chaser")
    if any(report["scout"] in tw["drivers"] for tw in tripwires):
        if "🛡️ Tripwire Guardian" not in badges:
            scout["points"] += 20
        give("🛡️ Tripwire Guardian")
    if scout["reports"] >= 3:
        give("🏅 Trusted Scout")
    scout["badges"] = sorted(badges)
    s.put_scout(mode, scout)
    # Everyone whose report helped trip the wire gets the badge too.
    for tw in tripwires:
        for name in tw["drivers"]:
            if name == scout["name"]:
                continue
            other = s.scout(mode, name)
            if "🛡️ Tripwire Guardian" not in other["badges"]:
                other["badges"] = sorted(set(other["badges"]) | {"🛡️ Tripwire Guardian"})
                other["points"] += 20
                s.put_scout(mode, other)
    return {"scout": scout, "new_badges": new}


# --------------------------------------------------------------- routes
def r_status(mode, body, at):
    s = store()
    closures, reports, fc = s.closures(mode), s.reports(mode), s.forecast(mode)
    status = decision.latest_status(closures, at)
    tws = decision.tripwires(reports, at)
    tw_cps = {t["checkpoint"] for t in tws}
    snow = None
    if fc:
        from .forecast import first_heavy_snow

        hit = first_heavy_snow(fc, route.beyond(route.GATE, "sissu"), at)
        if hit:
            snow = {"at": hit[0].isoformat(timespec="minutes"), "checkpoint": hit[1], "name": route.name(hit[1])}
    cps = []
    for c in route.CHECKPOINTS:
        st = status.get(c["id"])
        state = "open"
        if st:
            start = st.get("effective_from")
            active = not start or datetime.fromisoformat(start) <= at
            if st["status"] == "closed":
                state = "closed" if active else "closing"
            elif st["status"] == "restricted":
                state = "restricted" if active else "closing"
        if c["id"] in tw_cps:
            state = "stuck"
        cps.append({**c, "state": state, "update": st})
    recent = [r for r in reports if timedelta(0) <= at - datetime.fromisoformat(r["at"]) <= timedelta(hours=3)]
    board = sorted(s.scouts(mode), key=lambda x: -x["points"])[:5]
    return {
        "mode": mode,
        "at": at.isoformat(timespec="minutes"),
        "route": route.ROUTE_NAME,
        "checkpoints": cps,
        "updates": sorted([c for c in closures if datetime.fromisoformat(c["posted_at"]) <= at], key=lambda c: c["posted_at"], reverse=True)[:6],
        "reports": sorted(recent, key=lambda r: r["at"], reverse=True)[:10],
        "tripwires": tws,
        "heavy_snow": snow,
        "forecast_updated": fc and fc.get("updated_at"),
        "forecast_source": fc and fc.get("source"),
        "leaderboard": board,
        "model": agent.model_label(),
        "aws": {
            "region": os.environ.get("AWS_REGION", "local"),
            "function": os.environ.get("AWS_LAMBDA_FUNCTION_NAME", "local dev server"),
            "table": os.environ.get("TABLE_NAME", "PassOpen"),
            "records": len(closures) + len(reports) + len(board),
        },
        "samples": {"posts": demo.SAMPLE_POSTS, "stuck": demo.STUCK_REPORTS} if mode == "demo" else None,
    }


def r_check(mode, body, at):
    return check(mode, body.get("dest", "sissu"), bool(body.get("four_by_four")), at)


def r_ask(mode, body, at):
    lang = body.get("lang", "en")
    q = body.get("question", "").strip() or "Can we go to Sissu now?"
    four = bool(body.get("four_by_four"))
    verdict = check(mode, body.get("dest", "sissu"), four, at)
    try:
        answer = agent.advise(q, lang, lambda d, f: check(mode, d, f or four, at))
        by = agent.model_label()
    except Exception as e:
        print("advise failed:", repr(e))
        answer, by = verdict["headline"].get(lang, verdict["headline"]["en"]), "rules only (model unavailable)"
    return {"answer": answer, "answered_by": by, "verdict": verdict}


def r_post(mode, body, at):
    text = body.get("text", "").strip()
    if not text:
        raise ValueError("text is required")
    facts = agent.read_post(text)
    eff = facts.get("effective_from")
    closure = {
        "posted_at": at.isoformat(timespec="minutes"),
        "source": body.get("source") or "Official update",
        "raw": text,
        **facts,
        "effective_from": agent.today_at(eff, at).isoformat(timespec="minutes") if eff else None,
    }
    return store().add_closure(mode, closure)


def r_report(mode, body, at):
    kind = body.get("kind", "snowing")
    if kind not in {"clear", "snowing", "slippery", "stuck"}:
        raise ValueError("kind must be clear, snowing, slippery or stuck")
    if body.get("lat") is not None:
        lat, lon = float(body["lat"]), float(body["lon"])
    else:
        cp = route.BY_ID[body.get("checkpoint", "solang")]
        lat, lon = cp["lat"], cp["lon"]
    report = {
        "at": at.isoformat(timespec="minutes"),
        "scout": (body.get("scout") or "Anonymous scout")[:40],
        "kind": kind,
        "lat": lat,
        "lon": lon,
        "checkpoint": route.nearest(lat, lon),
        "note": (body.get("note") or "")[:200],
    }
    store().add_report(mode, report)
    tws = decision.tripwires(store().reports(mode), at)
    return {"report": report, "tripwires": tws, **award(mode, report, tws)}


def r_trip_start(mode, body, at):
    dest, four = body.get("dest", "sissu"), bool(body.get("four_by_four"))
    v = check(mode, dest, four, at)
    if v["verdict"] == "no_go":
        return {"trip": None, "verdict": v}
    trip = store().put_trip(mode, {
        "dest": dest, "four_by_four": four, "depart": at.isoformat(timespec="minutes"),
        "family": (body.get("family") or "Family")[:40], "lang": body.get("lang", "en"),
        "last_leave_by": v.get("leave_dest_by"),
    })
    if mode == "live" and v.get("leave_dest_by"):
        schedule_alert(trip, datetime.fromisoformat(v["leave_dest_by"]) - timedelta(minutes=20))
    return {"trip": trip_state(mode, trip, at), "verdict": v}


def r_trip_get(mode, body, at, trip_id):
    s = store()
    trip = s.trip(mode, trip_id)
    if not trip:
        raise LookupError("trip not found")
    trip = trip_state(mode, trip, at)
    if trip["verdict"].get("leave_dest_by"):
        trip["last_leave_by"] = trip["verdict"]["leave_dest_by"]
    s.put_trip(mode, trip)
    return {"trip": trip}


def r_demo_reset(mode, body, at):
    s = store()
    s.reset("demo")
    s.set_forecast("demo", demo.forecast())
    for c in demo.CLOSURES:
        s.add_closure("demo", dict(c))
    return {"ok": True, "start": demo.START.isoformat(timespec="minutes")}


def r_refresh(mode, body, at):
    return refresh({}, None)


ROUTES = {
    ("GET", "/api/status"): r_status,
    ("POST", "/api/check"): r_check,
    ("POST", "/api/ask"): r_ask,
    ("POST", "/api/posts"): r_post,
    ("POST", "/api/reports"): r_report,
    ("POST", "/api/trips"): r_trip_start,
    ("POST", "/api/demo/reset"): r_demo_reset,
    ("POST", "/api/refresh"): r_refresh,
}


def respond(code: int, body) -> dict:
    return {
        "statusCode": code,
        "headers": {"content-type": "application/json", "access-control-allow-origin": "*"},
        "body": json.dumps(body, ensure_ascii=False),
    }


def handler(event, context):
    """API Gateway HTTP API (payload v2) entry point."""
    method = event.get("requestContext", {}).get("http", {}).get("method", "GET")
    path = event.get("rawPath", "/")
    if method == "OPTIONS":
        return respond(204, {})
    qs = event.get("queryStringParameters") or {}
    try:
        body = json.loads(event.get("body") or "{}")
    except json.JSONDecodeError:
        return respond(400, {"error": "invalid JSON"})
    body = {**qs, **body}
    mode = "demo" if body.get("mode") == "demo" else "live"
    at = now_for(mode, body)
    try:
        if method == "GET" and path.startswith("/api/trips/"):
            return respond(200, r_trip_get(mode, body, at, path.rsplit("/", 1)[-1]))
        fn = ROUTES.get((method, path))
        if not fn:
            return respond(404, {"error": f"no route {method} {path}"})
        return respond(200, fn(mode, body, at))
    except (ValueError, KeyError) as e:
        return respond(400, {"error": str(e)})
    except LookupError as e:
        return respond(404, {"error": str(e)})
    except Exception as e:
        traceback.print_exc()
        return respond(500, {"error": type(e).__name__})


# ------------------------------------------------------ scheduled jobs
def refresh(event, context):
    """EventBridge Scheduler: every 10 minutes, store the latest live forecast."""
    fc = fetch_live()
    store().set_forecast("live", fc)
    print(json.dumps({"refreshed": fc["updated_at"], "checkpoints": len(fc["hourly"])}))
    return {"updated_at": fc["updated_at"]}


def trip_alert(event, context):
    """EventBridge Scheduler one-time schedule: 20 minutes before a trip's turn-back time."""
    trip = store().trip("live", event["trip_id"])
    if not trip:
        return {"missing": event["trip_id"]}
    trip = trip_state("live", trip, datetime.now(IST))
    trip["alerted_at"] = datetime.now(IST).isoformat(timespec="minutes")
    store().put_trip("live", trip)
    print(json.dumps({"trip": trip["id"], "state": trip["state"], "message": trip["message"]}, ensure_ascii=False))
    return {"state": trip["state"]}


def schedule_alert(trip: dict, when: datetime) -> None:
    arn, role = os.environ.get("TRIP_ALERT_ARN"), os.environ.get("SCHEDULER_ROLE_ARN")
    if not arn or not role or when <= datetime.now(IST):
        return
    import boto3

    try:
        boto3.client("scheduler").create_schedule(
            Name=f"passopen-trip-{trip['id']}",
            ScheduleExpression=f"at({when.strftime('%Y-%m-%dT%H:%M:%S')})",
            ScheduleExpressionTimezone="Asia/Kolkata",
            FlexibleTimeWindow={"Mode": "OFF"},
            ActionAfterCompletion="DELETE",
            Target={"Arn": arn, "RoleArn": role, "Input": json.dumps({"trip_id": trip["id"]})},
        )
    except Exception as e:
        print("schedule failed:", repr(e))
