"""The core rules: should a traveller go, and by when must they turn back.

Everything here is plain, testable Python. The AI agent explains these
answers but never invents the times.
"""

from datetime import datetime, timedelta

from . import route
from .forecast import first_heavy_snow

SAFETY_BUFFER = timedelta(minutes=30)  # be past the gate this long before snow turns heavy
MIN_STAY = timedelta(minutes=20)  # a trip shorter than this at the destination isn't worth it
TRIPWIRE_COUNT = 3
TRIPWIRE_KM = 2.0
TRIPWIRE_WINDOW = timedelta(minutes=30)


def parse(t: str) -> datetime:
    return datetime.fromisoformat(t)


def fmt(t: datetime) -> str:
    return t.strftime("%-I:%M %p")


# ---------------------------------------------------------------- tripwire
def tripwires(reports: list[dict], now: datetime) -> list[dict]:
    """Groups of 3+ different drivers reporting "stuck" within 2 km in 30 minutes."""
    recent = [r for r in reports if r["kind"] == "stuck" and timedelta(0) <= now - parse(r["at"]) <= TRIPWIRE_WINDOW]
    alerts, used = [], set()
    for r in recent:
        if r["id"] in used:
            continue
        near = [
            o
            for o in recent
            if o["id"] not in used and route.km_between(r["lat"], r["lon"], o["lat"], o["lon"]) <= TRIPWIRE_KM
        ]
        scouts = {o["scout"] for o in near}
        if len(scouts) >= TRIPWIRE_COUNT:
            used.update(o["id"] for o in near)
            lat = sum(o["lat"] for o in near) / len(near)
            lon = sum(o["lon"] for o in near) / len(near)
            cp = route.nearest(lat, lon)
            alerts.append(
                {
                    "checkpoint": cp,
                    "name": route.name(cp),
                    "drivers": sorted(scouts),
                    "since": min(o["at"] for o in near),
                    "lat": lat,
                    "lon": lon,
                }
            )
    return alerts


# ---------------------------------------------------------- official status
def latest_status(closures: list[dict], now: datetime) -> dict[str, dict]:
    """For each checkpoint, the newest official update already posted by `now`."""
    status: dict[str, dict] = {}
    for c in sorted(closures, key=lambda c: c["posted_at"]):
        if parse(c["posted_at"]) > now:
            continue
        for cp in c["checkpoints"]:
            status[cp] = c
    return status


# ------------------------------------------------------------------ verdict
def decide(
    dest: str,
    depart: datetime,
    forecast: dict | None,
    closures: list[dict],
    reports: list[dict],
    four_by_four: bool = False,
    now: datetime | None = None,
) -> dict:
    """Return the verdict for one route, destination and departure time.

    `now` is how far the information reaches (defaults to the departure time);
    a trip already on the road is re-checked with a later `now`.
    """
    now = now or depart
    outbound = timedelta(minutes=route.drive_minutes("manali", dest))
    back_to_gate = timedelta(minutes=route.drive_minutes(dest, route.GATE))
    path = route.beyond("manali", dest)
    beyond_gate = route.beyond(route.GATE, dest) if route.index(dest) > route.index(route.GATE) else []
    reasons, sources = [], []

    # 1. Drivers stuck on the way (tripwire), newest information of all.
    for tw in tripwires(reports, now):
        if tw["checkpoint"] in path:
            sources.append(f"{len(tw['drivers'])} Snow Scouts reports near {tw['name']}, since {fmt(parse(tw['since']))}")
            return _result("no_go", dest, depart, None, None, [
                f"{len(tw['drivers'])} drivers report being stuck near {tw['name']} in the last 30 minutes.",
                "Official closure may not be announced yet.",
            ], sources, safe_until=_last_before(path, tw["checkpoint"]))

    # 2. Official updates (police, district, BRO).
    status = latest_status(closures, now)
    danger, danger_why = None, None
    for cp in path:
        c = status.get(cp)
        if not c:
            continue
        src = f"{c['source']}, {fmt(parse(c['posted_at']))}"
        start = parse(c["effective_from"]) if c.get("effective_from") else None
        blocks_me = c["status"] == "closed" or (c["status"] == "restricted" and not four_by_four)
        if blocks_me and start and start > now:
            # A future closure or 4x4 rule: be back past it before it starts.
            if danger is None or start < danger:
                rule = "closes" if c["status"] == "closed" else "is 4×4 only"
                danger, danger_why = start, f"Road beyond {route.name(cp)} {rule} from {fmt(start)}, says {c['source'].replace(' (sample)', '')}."
            sources.append(src)
            continue
        if c["status"] == "closed":
            sources.append(src)
            return _result("no_go", dest, depart, None, None, [
                f"Road is officially closed at {route.name(cp)}.",
            ], sources, safe_until=_last_before(path, cp))
        elif c["status"] == "restricted" and c.get("vehicles") == "4x4":
            sources.append(src)
            if not four_by_four:
                return _result("no_go", dest, depart, None, None, [
                    f"Beyond {route.name(cp)}, only 4×4 vehicles are allowed.",
                ], sources, safe_until=_last_before(path, cp))
            reasons.append(f"Beyond {route.name(cp)}, 4×4 only.")

    # 3. Forecast: heavy snow beyond the gate.
    if forecast:
        snow = first_heavy_snow(forecast, beyond_gate or [dest], depart)
        if snow:
            snow_at = snow[0] - SAFETY_BUFFER
            if danger is None or snow_at < danger:
                danger = snow_at
                danger_why = f"Heavy snow forecast near {route.name(snow[1])} from {fmt(snow[0])}."
        sources.append(f"{forecast.get('source', 'Forecast')}, updated {fmt(parse(forecast['updated_at']))}")

    if danger is None:
        return _result("go", dest, depart, None, None, reasons or ["No closures and no heavy snow in the forecast."], sources)

    # Danger is the time to be back past the gate (Solang Nala).
    leave_by = danger - back_to_gate
    arrive = depart + outbound
    reasons.insert(0, danger_why)
    if not beyond_gate:
        # Destination is before the gate, so the trip is not cut off by snow beyond it.
        return _result("go", dest, depart, None, None, reasons, sources)
    if arrive + MIN_STAY > leave_by:
        reasons.append(f"You'd reach {route.name(dest)} at {fmt(arrive)}, too late to get back past Solang Nala in time.")
        return _result("no_go", dest, depart, None, danger, reasons, sources, safe_until=route.GATE)
    return _result("go_turn_back", dest, depart, leave_by, danger, reasons, sources)


def _last_before(path: list[str], cp: str) -> str:
    i = route.index(cp)
    return route.IDS[max(0, i - 1)]


def _result(verdict, dest, depart, leave_by, back_by, reasons, sources, safe_until=None) -> dict:
    return {
        "verdict": verdict,
        "dest": dest,
        "dest_name": route.name(dest),
        "depart": depart.isoformat(timespec="minutes"),
        "leave_dest_by": leave_by.isoformat(timespec="minutes") if leave_by else None,
        "back_past_gate_by": back_by.isoformat(timespec="minutes") if back_by else None,
        "gate_name": route.name(route.GATE),
        "safe_until": safe_until,
        "safe_until_name": route.name(safe_until) if safe_until else None,
        "reasons": reasons,
        "sources": list(dict.fromkeys(sources)),
        "headline": headlines(verdict, dest, leave_by, back_by, safe_until),
    }


def headlines(verdict, dest, leave_by, back_by, safe_until) -> dict:
    d, g = route.name(dest), route.name(route.GATE)
    s = route.name(safe_until) if safe_until else None
    if verdict == "go":
        return {"en": f"✅ Go to {d}.", "hi": f"✅ {d} जा सकते हैं।", "ta": f"✅ {d} போகலாம்."}
    if verdict == "go_turn_back":
        b, l = fmt(back_by), fmt(leave_by)
        return {
            "en": f"✅ Go, but leave {d} by {l} and be back past {g} by {b}.",
            "hi": f"✅ जाइए, पर {l} तक {d} से निकलें और {b} तक {g} पार कर लें।",
            "ta": f"✅ போகலாம், ஆனால் {l}-க்குள் {d}-லிருந்து கிளம்பி, {b}-க்குள் {g} தாண்டி வந்துவிடுங்கள்.",
        }
    tail_en = f" Go only up to {s}." if s else ""
    tail_hi = f" सिर्फ़ {s} तक जाएँ।" if s else ""
    tail_ta = f" {s} வரை மட்டும் போகலாம்." if s else ""
    return {
        "en": f"⛔ Don't go to {d} now.{tail_en}",
        "hi": f"⛔ अभी {d} न जाएँ।{tail_hi}",
        "ta": f"⛔ இப்போது {d} போக வேண்டாம்.{tail_ta}",
    }
