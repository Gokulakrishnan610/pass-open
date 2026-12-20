"""Hourly snowfall forecast for every checkpoint, from Open-Meteo (free, no key)."""

import json
import urllib.request
from datetime import datetime, timezone, timedelta

from .route import CHECKPOINTS

IST = timezone(timedelta(hours=5, minutes=30))
URL = (
    "https://api.open-meteo.com/v1/forecast?latitude={lat}&longitude={lon}"
    "&hourly=snowfall,visibility&timezone=Asia%2FKolkata&forecast_days=2"
)

# Snowfall (cm per hour) at which a hill road gets dangerous for normal cars.
HEAVY_CM_PER_HOUR = 1.0


def fetch_live() -> dict:
    lat = ",".join(str(c["lat"]) for c in CHECKPOINTS)
    lon = ",".join(str(c["lon"]) for c in CHECKPOINTS)
    with urllib.request.urlopen(URL.format(lat=lat, lon=lon), timeout=15) as r:
        data = json.load(r)
    if isinstance(data, dict):
        data = [data]
    hourly = {}
    for cp, loc in zip(CHECKPOINTS, data):
        h = loc["hourly"]
        hourly[cp["id"]] = {t: (s or 0.0) for t, s in zip(h["time"], h["snowfall"])}
    return {
        "source": "Open-Meteo",
        "updated_at": datetime.now(IST).isoformat(timespec="minutes"),
        "hourly": hourly,
    }


def first_heavy_snow(forecast: dict, checkpoints: list[str], after: datetime) -> tuple[datetime, str] | None:
    """Earliest hour after `after` with heavy snow at any of the checkpoints."""
    best = None
    for cp in checkpoints:
        for t, cm in forecast.get("hourly", {}).get(cp, {}).items():
            when = datetime.fromisoformat(t).replace(tzinfo=IST)
            if when + timedelta(hours=1) <= after or cm < HEAVY_CM_PER_HOUR:
                continue
            if best is None or when < best[0]:
                best = (when, cp)
    return best
