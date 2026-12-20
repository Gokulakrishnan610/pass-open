"""A replayable sample day (28 December) so the whole story can be shown in minutes.

All data here is made up for the demo. It is not a record of a real day.
"""

from datetime import datetime, timedelta

from .forecast import IST
from .route import IDS

DAY = datetime(2026, 12, 28, tzinfo=IST)
START = DAY.replace(hour=11, minute=30)

BEYOND_GATE = {"dhundi", "south_portal", "north_portal", "sissu"}


def forecast() -> dict:
    hourly = {}
    for cp in IDS:
        series = {}
        for h in range(0, 48):
            t = DAY + timedelta(hours=h)
            hour = h % 24 if h < 24 else 24  # second day: keep snowing
            if cp in BEYOND_GATE:
                cm = 0.0 if hour < 14 else 0.3 if hour == 14 else 0.6 if hour == 15 else 1.8 if hour < 20 else 1.2
            else:
                cm = 0.0 if hour < 16 else 0.4 if hour < 18 else 0.9
            series[t.strftime("%Y-%m-%dT%H:%M")] = cm
        hourly[cp] = series
    return {
        "source": "Open-Meteo (sample day)",
        "updated_at": DAY.replace(hour=11).isoformat(timespec="minutes"),
        "hourly": hourly,
    }


CLOSURES = [
    {
        "posted_at": DAY.replace(hour=9, minute=30).isoformat(timespec="minutes"),
        "source": "Kullu Police (sample)",
        "raw": "Atal Tunnel Rohtang open for all vehicles today. Drive slow, roads slippery near Solang Nala.",
        "checkpoints": ["south_portal", "north_portal"],
        "status": "open",
        "vehicles": "all",
        "effective_from": None,
        "summary_en": "Atal Tunnel is open for all vehicles. Roads are slippery near Solang Nala.",
        "parsed_by": "sample data",
    }
]

# Posts the demo "desk" can paste in, in the order the story uses them.
SAMPLE_POSTS = [
    {
        "time": "12:40",
        "source": "Kullu Police (sample)",
        "text": "सूचना: मौसम विभाग के अनुसार बर्फबारी की संभावना। आज दोपहर 3:00 बजे के बाद सोलंग नाला से आगे केवल 4x4 वाहनों को ही जाने की अनुमति होगी। पर्यटक समय से लौटें।",
    },
    {
        "time": "15:20",
        "source": "Lahaul-Spiti Police (sample)",
        "text": "Due to heavy snowfall, traffic beyond Solang Nala is closed for all vehicles with immediate effect. Tourists are requested not to travel.",
    },
]

# Three different drivers stuck near Dhundi within a few minutes: trips the wire.
STUCK_REPORTS = [
    {"time": "14:02", "scout": "Rahul (Delhi)", "lat": 32.3528, "lon": 77.1433},
    {"time": "14:06", "scout": "Meena (Pune)", "lat": 32.3541, "lon": 77.1426},
    {"time": "14:09", "scout": "Arif (Lucknow)", "lat": 32.3517, "lon": 77.1440},
]
