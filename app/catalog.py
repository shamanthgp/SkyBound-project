"""Flight catalog, airports, dynamic route generation, and server-side fare pricing."""

from __future__ import annotations

import hashlib
import math
from typing import Any

AIRPORTS: list[dict[str, Any]] = [
    {"code": "DEL", "city": "Delhi", "name": "Indira Gandhi International", "lat": 28.5562, "lon": 77.1000},
    {"code": "BOM", "city": "Mumbai", "name": "Chhatrapati Shivaji Maharaj Intl", "lat": 19.0896, "lon": 72.8656},
    {"code": "BLR", "city": "Bengaluru", "name": "Kempegowda International", "lat": 13.1986, "lon": 77.7066},
    {"code": "MAA", "city": "Chennai", "name": "Chennai International", "lat": 12.9941, "lon": 80.1709},
    {"code": "HYD", "city": "Hyderabad", "name": "Rajiv Gandhi International", "lat": 17.2403, "lon": 78.4294},
    {"code": "CCU", "city": "Kolkata", "name": "Netaji Subhas Chandra Bose Intl", "lat": 22.6547, "lon": 88.4467},
    {"code": "COK", "city": "Kochi", "name": "Cochin International", "lat": 10.1520, "lon": 76.4019},
    {"code": "GOI", "city": "Goa", "name": "Dabolim Airport", "lat": 15.3808, "lon": 73.8314},
    {"code": "PNQ", "city": "Pune", "name": "Pune International", "lat": 18.5821, "lon": 73.9197},
    {"code": "AMD", "city": "Ahmedabad", "name": "Sardar Vallabhbhai Patel Intl", "lat": 23.0772, "lon": 72.6347},
    {"code": "JAI", "city": "Jaipur", "name": "Jaipur International", "lat": 26.8242, "lon": 75.8122},
]

AIRPORT_BY_CODE: dict[str, dict[str, Any]] = {a["code"]: a for a in AIRPORTS}

CLASS_MULTIPLIERS: dict[str, float] = {
    "Economy": 1.0,
    "Premium": 1.2,
    "Business": 2.0,
}

EXTRA_LEGROOM_ROWS: set[int] = {10, 12}
EXTRA_LEGROOM_FEE: int = 1500
BASE_OCCUPIED_SEATS: list[str] = ["10B", "11C", "11D", "14F", "15A", "16E", "17B", "18D"]
SEAT_ROWS: list[int] = [10, 11, 12, 14, 15, 16, 17, 18]
SEAT_LETTERS: list[str] = ["A", "B", "C", "D", "E", "F"]

AIRLINE_TEMPLATES: list[dict[str, Any]] = [
    {
        "airline": "Vistara",
        "prefix": "UK",
        "planeModel": "Airbus A320neo",
        "amenityScore": 9.6,
        "depMinutes": 18 * 60 + 15,
        "priceFactor": 0.90,
        "amenities": {"wifi": True, "legroom": True, "meal": True, "power": True, "entertainment": True, "priority": True},
        "details": {
            "wifiSpeed": "High-Speed (30 Mbps)",
            "powerOutlets": "AC & USB-C at every seat",
            "screenSize": '11" HD touchscreen',
            "seatPitch": '33" (Extra legroom)',
            "seatWidth": '18" recliner',
            "seatLayout": "3-3 layout",
        },
    },
    {
        "airline": "IndiGo",
        "prefix": "6E",
        "planeModel": "Airbus A321neo",
        "amenityScore": 9.2,
        "depMinutes": 10 * 60 + 45,
        "priceFactor": 1.12,
        "amenities": {"wifi": True, "legroom": True, "meal": True, "power": True, "entertainment": True, "priority": True},
        "details": {
            "wifiSpeed": "High-Speed (50 Mbps)",
            "powerOutlets": "AC & USB-C at every seat",
            "screenSize": '13" 4K HDR touchscreen',
            "seatPitch": '34" (Extra legroom)',
            "seatWidth": '18.5" recliner',
            "seatLayout": "3-3 layout",
        },
    },
    {
        "airline": "Akasa Air",
        "prefix": "QP",
        "planeModel": "Boeing 737 MAX 8",
        "amenityScore": 8.2,
        "depMinutes": 8 * 60 + 30,
        "priceFactor": 0.94,
        "amenities": {"wifi": False, "legroom": True, "meal": True, "power": True, "entertainment": False, "priority": False},
        "details": {
            "wifiSpeed": "Not available",
            "powerOutlets": "USB-A & USB-C at every seat",
            "screenSize": "Personal device holder",
            "seatPitch": '32" (Comfort pitch)',
            "seatWidth": '17.5" standard',
            "seatLayout": "3-3 layout",
        },
    },
    {
        "airline": "Air India",
        "prefix": "AI",
        "planeModel": "Boeing 787-8 Dreamliner",
        "amenityScore": 7.9,
        "depMinutes": 11 * 60 + 20,
        "priceFactor": 1.04,
        "amenities": {"wifi": True, "legroom": False, "meal": True, "power": True, "entertainment": True, "priority": False},
        "details": {
            "wifiSpeed": "Standard (10 Mbps)",
            "powerOutlets": "Shared AC outlets",
            "screenSize": '10" HD touchscreen',
            "seatPitch": '31" (Standard legroom)',
            "seatWidth": '17.2" standard',
            "seatLayout": "3-3-3 widebody layout",
        },
    },
    {
        "airline": "SpiceJet",
        "prefix": "SG",
        "planeModel": "Boeing 737-800",
        "amenityScore": 6.8,
        "depMinutes": 6 * 60 + 15,
        "priceFactor": 1.32,
        "amenities": {"wifi": False, "legroom": False, "meal": False, "power": True, "entertainment": False, "priority": False},
        "details": {
            "wifiSpeed": "Not available",
            "powerOutlets": "USB-A port only",
            "screenSize": "No seatback screens",
            "seatPitch": '30" (Compact legroom)',
            "seatWidth": '17" standard',
            "seatLayout": "3-3 layout",
        },
    },
]

CURATED_DEALS: list[dict[str, Any]] = [
    {
        "id": "deal-blr",
        "origin": "Delhi (DEL)",
        "dest": "Bengaluru (BLR)",
        "city": "Bengaluru",
        "region": "Karnataka, India",
        "tagline": "Tech capital & garden boulevards",
        "badge": "Best Amenities Combo",
        "image": "/images/dest-bengaluru.jpg",
        "originalPrice": 8400,
    },
    {
        "id": "deal-bom",
        "origin": "Delhi (DEL)",
        "dest": "Mumbai (BOM)",
        "city": "Mumbai",
        "region": "Maharashtra, India",
        "tagline": "Coastal promenade & skyline",
        "badge": "Top Discounted",
        "image": "/images/dest-mumbai.jpg",
        "originalPrice": 7800,
    },
    {
        "id": "deal-cok",
        "origin": "Delhi (DEL)",
        "dest": "Kochi (COK)",
        "city": "Kochi",
        "region": "Kerala, India",
        "tagline": "Backwaters & heritage harbor",
        "badge": "Selling Fast",
        "image": "/images/dest-kochi.jpg",
        "originalPrice": 6200,
    },
    {
        "id": "deal-goi",
        "origin": "Delhi (DEL)",
        "dest": "Goa (GOI)",
        "city": "Goa",
        "region": "West Coast, India",
        "tagline": "Sun-warmed beaches & palms",
        "badge": "Comfort Saver",
        "image": "/images/dest-goa.jpg",
        "originalPrice": 7200,
    },
]


def extract_airport_code(value: str) -> str:
    raw = (value or "").strip().upper()
    if "(" in raw and ")" in raw:
        inside = raw[raw.rfind("(") + 1: raw.rfind(")")].strip()
        if inside in AIRPORT_BY_CODE:
            return inside
    if raw in AIRPORT_BY_CODE:
        return raw
    for code, info in AIRPORT_BY_CODE.items():
        if info["city"].upper() in raw:
            return code
    return "DEL"


def format_airport_label(code: str) -> str:
    info = AIRPORT_BY_CODE.get(code, AIRPORT_BY_CODE["DEL"])
    return f"{info['city']} ({info['code']})"


def _haversine_km(a: dict[str, Any], b: dict[str, Any]) -> float:
    r = 6371.0
    lat1, lat2 = math.radians(a["lat"]), math.radians(b["lat"])
    dlat = math.radians(b["lat"] - a["lat"])
    dlon = math.radians(b["lon"] - a["lon"])
    h = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return 2 * r * math.asin(math.sqrt(h))


def _format_minutes_ampm(total_minutes: int) -> str:
    wrapped = total_minutes % (24 * 60)
    hour24, minute = divmod(wrapped, 60)
    suffix = "PM" if hour24 >= 12 else "AM"
    hour12 = hour24 % 12 or 12
    return f"{hour12:02d}:{minute:02d} {suffix}"


def _duration_minutes(duration_str: str) -> int:
    hours = 0
    minutes = 0
    if "h" in duration_str:
        h_part, _, rest = duration_str.partition("h")
        hours = int(h_part.strip() or 0)
        minutes = int(rest.replace("m", "").strip() or 0)
    return hours * 60 + minutes


def generate_flights(origin_input: str = "DEL", dest_input: str = "BOM") -> list[dict[str, Any]]:
    orig_code = extract_airport_code(origin_input)
    dest_code = extract_airport_code(dest_input)
    if orig_code == dest_code:
        dest_code = "BOM" if orig_code != "BOM" else "BLR"

    orig = AIRPORT_BY_CODE[orig_code]
    dest = AIRPORT_BY_CODE[dest_code]
    distance_km = _haversine_km(orig, dest)

    # Estimate realistic Indian domestic flight duration & fare
    base_duration_min = max(65, int(round(distance_km / 12.2 + 30) / 5) * 5)
    base_fare_anchor = int(round((2600 + distance_km * 1.42) / 100) * 100)

    route_seed = int(hashlib.sha256(f"{orig_code}-{dest_code}".encode()).hexdigest()[:6], 16)
    flights: list[dict[str, Any]] = []

    for idx, tpl in enumerate(AIRLINE_TEMPLATES):
        jitter = ((route_seed + idx * 173) % 7) * 5 - 15
        dur_min = max(60, base_duration_min + idx * 5 if idx % 2 else base_duration_min)
        dep_min = tpl["depMinutes"] + jitter
        arr_min = dep_min + dur_min

        base_price = int(round((base_fare_anchor * tpl["priceFactor"]) / 100) * 100)
        tax_price = 500 if base_price < 5000 else (600 if base_price < 7500 else 900)
        flight_num = 100 + ((route_seed + idx * 319) % 850)
        flight_id = f"{orig_code}-{dest_code}-{tpl['prefix']}{flight_num}"

        hours, mins = divmod(dur_min, 60)
        flights.append({
            "id": flight_id,
            "flightCode": f"{tpl['prefix']}-{flight_num}",
            "airline": tpl["airline"],
            "price": base_price + tax_price,
            "basePrice": base_price,
            "taxPrice": tax_price,
            "departureTime": _format_minutes_ampm(dep_min),
            "arrivalTime": _format_minutes_ampm(arr_min),
            "duration": f"{hours}h {mins:02d}m",
            "durationMinutes": dur_min,
            "stops": "Non-stop",
            "origin": format_airport_label(orig_code),
            "dest": format_airport_label(dest_code),
            "originCode": orig_code,
            "destCode": dest_code,
            "amenityScore": tpl["amenityScore"],
            "planeModel": tpl["planeModel"],
            "amenities": tpl["amenities"],
            "details": tpl["details"],
        })

    return flights


def find_flight_by_id(flight_id: str) -> dict[str, Any] | None:
    parts = (flight_id or "").split("-")
    if len(parts) < 3:
        return None
    orig_code, dest_code = parts[0].upper(), parts[1].upper()
    if orig_code not in AIRPORT_BY_CODE or dest_code not in AIRPORT_BY_CODE:
        return None
    for flight in generate_flights(orig_code, dest_code):
        if flight["id"] == flight_id:
            return flight
    return None


def filter_and_sort_flights(
    flights: list[dict[str, Any]],
    max_price: int | None = None,
    min_score: float | None = None,
    amenities: list[str] | None = None,
    airlines: list[str] | None = None,
    sort_by: str = "best",
) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    req_amenities = [a.strip().lower() for a in (amenities or []) if a.strip()]
    allowed_airlines = {a.strip().lower() for a in (airlines or []) if a.strip()}

    for f in flights:
        if max_price is not None and f["price"] > max_price:
            continue
        if min_score is not None and f["amenityScore"] < min_score:
            continue
        if allowed_airlines and f["airline"].lower() not in allowed_airlines:
            continue
        if any(not f["amenities"].get(a) for a in req_amenities):
            continue
        result.append(f)

    if sort_by == "price-low":
        result.sort(key=lambda x: x["price"])
    elif sort_by == "amenities-high":
        result.sort(key=lambda x: x["amenityScore"], reverse=True)
    elif sort_by == "duration":
        result.sort(key=lambda x: x.get("durationMinutes", _duration_minutes(x["duration"])))
    else:
        result.sort(key=lambda x: x["amenityScore"] / max(x["price"], 1), reverse=True)

    return result


def compute_fare_inr(flight: dict[str, Any], flight_class: str, seat: str) -> int:
    multiplier = CLASS_MULTIPLIERS.get(flight_class, 1.0)
    seat_row = int("".join(ch for ch in seat if ch.isdigit()) or 0)
    upgrade = EXTRA_LEGROOM_FEE if seat_row in EXTRA_LEGROOM_ROWS else 0
    return int(round(flight["basePrice"] * multiplier)) + int(flight["taxPrice"]) + upgrade


def format_inr(amount: int) -> str:
    # Indian grouping format (e.g. ₹12,400)
    s = str(int(amount))
    if len(s) <= 3:
        return f"₹{s}"
    last3 = s[-3:]
    rest = s[:-3]
    groups: list[str] = []
    while len(rest) > 2:
        groups.insert(0, rest[-2:])
        rest = rest[:-2]
    if rest:
        groups.insert(0, rest)
    return f"₹{','.join(groups)},{last3}"


def build_deals_with_fares() -> list[dict[str, Any]]:
    deals = []
    for d in CURATED_DEALS:
        flights = generate_flights(d["origin"], d["dest"])
        lowest = min(f["price"] for f in flights)
        deals.append({
            **d,
            "price": lowest,
            "priceFormatted": format_inr(lowest),
            "originalPriceFormatted": format_inr(max(d["originalPrice"], lowest + 1400)),
        })
    return deals


def build_price_history(origin_input: str = "DEL", dest_input: str = "BOM") -> dict[str, Any]:
    flights = generate_flights(origin_input, dest_input)
    current = min(f["price"] for f in flights)
    seed = int(hashlib.sha256(f"hist-{flights[0]['originCode']}-{flights[0]['destCode']}".encode()).hexdigest()[:4], 16)
    offsets = [1400, 1100, 1550, 900, 650, 1050, 400, 0]
    points = [current + off + ((seed + i * 71) % 300) - 100 for i, off in enumerate(offsets[:-1])] + [current]
    drop = points[0] - current
    return {
        "originCode": flights[0]["originCode"],
        "destCode": flights[0]["destCode"],
        "destCity": AIRPORT_BY_CODE[flights[0]["destCode"]]["city"],
        "currentPrice": current,
        "currentFormatted": format_inr(current),
        "change": -drop,
        "changeFormatted": f"-{format_inr(drop)}" if drop > 0 else f"+{format_inr(abs(drop))}",
        "points": points,
    }
