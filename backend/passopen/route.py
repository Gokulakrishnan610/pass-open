"""The Manali -> Sissu route through the Atal Tunnel, split into checkpoints.

Coordinates and elevations (metres) are approximate. The Atal Tunnel is
9.02 km long, at about 3,000 m. Drive times are typical winter-traffic minutes
from the previous checkpoint.
"""

from math import asin, cos, radians, sin, sqrt

ROUTE_ID = "manali-sissu"
ROUTE_NAME = "Manali → Sissu (Atal Tunnel)"

# The police usually stop traffic at Solang Nala when snow sets in, so this is
# the point a traveller has to be back past.
GATE = "solang"

CHECKPOINTS = [
    {"id": "manali", "name": "Manali", "lat": 32.2432, "lon": 77.1892, "drive_min": 0, "elev_m": 2050},
    {"id": "palchan", "name": "Palchan", "lat": 32.2960, "lon": 77.1690, "drive_min": 20, "elev_m": 2270},
    {"id": "solang", "name": "Solang Nala", "lat": 32.3166, "lon": 77.1580, "drive_min": 20, "elev_m": 2480},
    {"id": "dhundi", "name": "Dhundi", "lat": 32.3530, "lon": 77.1430, "drive_min": 20, "elev_m": 2900},
    {"id": "south_portal", "name": "Atal Tunnel (South Portal)", "lat": 32.3690, "lon": 77.1450, "drive_min": 15, "elev_m": 3060},
    {"id": "north_portal", "name": "Atal Tunnel (North Portal)", "lat": 32.4380, "lon": 77.1620, "drive_min": 15, "elev_m": 3070},
    {"id": "sissu", "name": "Sissu", "lat": 32.4823, "lon": 77.1236, "drive_min": 20, "elev_m": 3130},
]

IDS = [c["id"] for c in CHECKPOINTS]
BY_ID = {c["id"]: c for c in CHECKPOINTS}


def index(cp_id: str) -> int:
    return IDS.index(cp_id)


def name(cp_id: str) -> str:
    return BY_ID[cp_id]["name"]


def drive_minutes(a: str, b: str) -> int:
    """Minutes to drive between two checkpoints, in either direction."""
    i, j = sorted((index(a), index(b)))
    return sum(CHECKPOINTS[k]["drive_min"] for k in range(i + 1, j + 1))


def beyond(cp_id: str, upto: str) -> list[str]:
    """Checkpoints after cp_id, up to and including upto."""
    return IDS[index(cp_id) + 1 : index(upto) + 1]


def km_between(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    lat1, lon1, lat2, lon2 = map(radians, (lat1, lon1, lat2, lon2))
    h = sin((lat2 - lat1) / 2) ** 2 + cos(lat1) * cos(lat2) * sin((lon2 - lon1) / 2) ** 2
    return 6371 * 2 * asin(sqrt(h))


def nearest(lat: float, lon: float) -> str:
    return min(CHECKPOINTS, key=lambda c: km_between(lat, lon, c["lat"], c["lon"]))["id"]
