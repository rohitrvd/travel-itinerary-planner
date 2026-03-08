import time
import math
import requests
from geopy.geocoders import Nominatim, Photon
from itinerary_engine import DayPlan

_geolocator = Nominatim(user_agent="travel-itinerary-planner/1.0")
_photon = Photon(user_agent="travel-itinerary-planner/1.0")


def _within_region(lat: float, lon: float, city_lat: float, city_lon: float, max_km: float = 150) -> bool:
    """Return True if (lat, lon) is within max_km of the city centre."""
    dlat = math.radians(lat - city_lat)
    dlon = math.radians(lon - city_lon)
    a = (math.sin(dlat / 2) ** 2
         + math.cos(math.radians(city_lat)) * math.cos(math.radians(lat)) * math.sin(dlon / 2) ** 2)
    return 6371 * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a)) <= max_km

TRANSPORT_PROFILE = {
    "walk": "foot",
    "bus": "driving",   # OSRM public server only supports driving/foot/bike
    "taxi": "driving",
    "drive": "driving",
}

TRANSPORT_COLOR = {
    "walk": "#16a34a",   # green
    "bus": "#7c3aed",    # purple
    "taxi": "#ca8a04",   # amber
    "drive": "#2563EB",  # blue
}

TRANSPORT_LABEL = {
    "walk": "🚶 Walk",
    "bus": "🚌 Bus",
    "taxi": "🚕 Taxi",
    "drive": "🚗 Drive",
}


def geocode_destinations(destinations: list[str]) -> list[dict]:
    results = []
    for name in destinations:
        location = None
        # Try Photon first (no strict rate limit), then Nominatim as fallback
        for geocoder in [_photon, _geolocator]:
            try:
                location = geocoder.geocode(name, timeout=10)
            except Exception:
                location = None
            time.sleep(1)
            if location:
                break
        if location:
            results.append({"name": name, "lat": location.latitude, "lon": location.longitude, "error": None})
        else:
            results.append({"name": name, "lat": None, "lon": None, "error": f"Could not find '{name}'"})
    return results


def get_route_segment(coord1: tuple, coord2: tuple, profile: str = "driving") -> dict:
    lat1, lon1 = coord1
    lat2, lon2 = coord2
    # OSRM public server supports: driving, foot, bike
    osrm_profile = profile if profile in ("driving", "foot", "bike") else "driving"
    url = (
        f"http://router.project-osrm.org/route/v1/{osrm_profile}/"
        f"{lon1},{lat1};{lon2},{lat2}"
        f"?overview=full&geometries=polyline"
    )
    try:
        resp = requests.get(url, timeout=15)
        resp.raise_for_status()
        data = resp.json()
        if data.get("code") != "Ok" or not data.get("routes"):
            return {"distance_km": None, "duration_mins": None, "geometry": None, "error": "No route found"}
        route = data["routes"][0]
        return {
            "distance_km": round(route["distance"] / 1000, 1),
            "duration_mins": round(route["duration"] / 60),
            "geometry": route["geometry"],
            "error": None,
        }
    except requests.RequestException as e:
        return {"distance_km": None, "duration_mins": None, "geometry": None, "error": str(e)}


def decode_polyline(encoded: str) -> list[tuple[float, float]]:
    coords = []
    index = 0
    lat = 0
    lon = 0
    length = len(encoded)

    while index < length:
        result = 0
        shift = 0
        while True:
            b = ord(encoded[index]) - 63
            index += 1
            result |= (b & 0x1F) << shift
            shift += 5
            if b < 0x20:
                break
        dlat = ~(result >> 1) if result & 1 else result >> 1
        lat += dlat

        result = 0
        shift = 0
        while True:
            b = ord(encoded[index]) - 63
            index += 1
            result |= (b & 0x1F) << shift
            shift += 5
            if b < 0x20:
                break
        dlon = ~(result >> 1) if result & 1 else result >> 1
        lon += dlon

        coords.append((lat / 1e5, lon / 1e5))

    return coords


def _overpass_search(name: str, city_lat: float, city_lon: float, radius_m: int = 30000) -> tuple:
    """Search OSM Overpass API for a named POI near city coordinates."""
    # Escape special regex chars in name
    safe_name = name.replace('"', '\\"').replace("'", "\\'")
    query = f"""
[out:json][timeout:15];
(
  node["name"~"{safe_name}",i](around:{radius_m},{city_lat},{city_lon});
  way["name"~"{safe_name}",i](around:{radius_m},{city_lat},{city_lon});
);
out center 1;
"""
    try:
        resp = requests.post("https://overpass-api.de/api/interpreter", data={"data": query}, timeout=20)
        resp.raise_for_status()
        elements = resp.json().get("elements", [])
        if elements:
            el = elements[0]
            lat = el.get("center", {}).get("lat") or el.get("lat")
            lon = el.get("center", {}).get("lon") or el.get("lon")
            if lat and lon:
                return lat, lon
    except Exception:
        pass
    return None, None


def get_day_routes(day: DayPlan) -> dict:
    """Build activity slots using Gemini-provided coordinates, with geocoding as fallback."""
    slots = [
        {
            "label": "Morning",   "emoji": "🌅",
            "name": day.morning_location,   "activity": day.morning_activity,
            "lat": day.morning_lat,         "lon": day.morning_lon,
        },
        {
            "label": "Afternoon", "emoji": "☀️",
            "name": day.afternoon_location, "activity": day.afternoon_activity,
            "lat": day.afternoon_lat,       "lon": day.afternoon_lon,
        },
        {
            "label": "Evening",   "emoji": "🌙",
            "name": day.evening_location,   "activity": day.evening_activity,
            "lat": day.evening_lat,         "lon": day.evening_lon,
        },
    ]
    transports = [day.morning_to_afternoon_transport, day.afternoon_to_evening_transport]

    # Derive city centre from Gemini-provided slot coordinates (no Nominatim call needed)
    city_name = day.city.split(",")[0].strip()
    gemini_coords = [
        (s["lat"], s["lon"]) for s in slots
        if s.get("lat") is not None and s.get("lon") is not None
    ]
    if gemini_coords:
        city_lat = sum(c[0] for c in gemini_coords) / len(gemini_coords)
        city_lon = sum(c[1] for c in gemini_coords) / len(gemini_coords)
    else:
        city_lat = None
        city_lon = None

    # Validate Gemini coordinates — if outside the expected region, fall back to geocoding
    for slot in slots:
        gemini_ok = (
            slot["lat"] is not None
            and slot["lon"] is not None
            and (city_lat is None or _within_region(slot["lat"], slot["lon"], city_lat, city_lon))
        )
        if gemini_ok:
            slot["error"] = None
            continue

        # Gemini coords missing or wrong — fall back to constrained geocoding
        slot["lat"] = None
        slot["lon"] = None
        full_name = slot["name"]
        landmark = full_name.split(",")[0].strip()

        delta = 1.5
        viewbox = [(city_lat + delta, city_lon - delta), (city_lat - delta, city_lon + delta)] if city_lat else None

        queries = []
        if viewbox:
            queries += [
                (full_name,                  _geolocator, {"viewbox": viewbox, "bounded": True}),
                (f"{landmark}, {day.city}",  _geolocator, {"viewbox": viewbox, "bounded": True}),
                (f"{landmark}, {city_name}", _geolocator, {"viewbox": viewbox, "bounded": True}),
                (landmark,                   _geolocator, {"viewbox": viewbox, "bounded": True}),
                (full_name,                  _photon,     {"location_bias": (city_lat, city_lon)}),
                (f"{landmark}, {city_name}", _photon,     {"location_bias": (city_lat, city_lon)}),
            ]

        loc = None
        for query, geocoder, kwargs in queries:
            try:
                result = geocoder.geocode(query, timeout=10, **kwargs)
            except Exception:
                result = None
            time.sleep(0.5)
            if result and (city_lat is None or _within_region(result.latitude, result.longitude, city_lat, city_lon)):
                loc = result
                break

        if loc:
            slot["lat"] = loc.latitude
            slot["lon"] = loc.longitude
            slot["error"] = None
        elif city_lat:
            olat, olon = _overpass_search(landmark, city_lat, city_lon)
            if olat:
                slot["lat"] = olat
                slot["lon"] = olon
                slot["error"] = None
            else:
                slot["lat"] = city_lat
                slot["lon"] = city_lon
                slot["error"] = f"Could not locate '{full_name}' — using city centre"
        else:
            slot["error"] = f"Could not locate '{full_name}'"

    # Route between consecutive locations
    segments = []
    for i in range(len(slots) - 1):
        a, b = slots[i], slots[i + 1]
        transport = transports[i]
        if a["lat"] is not None and b["lat"] is not None:
            profile = TRANSPORT_PROFILE.get(transport, "driving")
            seg = get_route_segment((a["lat"], a["lon"]), (b["lat"], b["lon"]), profile=profile)
        else:
            seg = {"distance_km": None, "duration_mins": None, "geometry": None, "error": "Missing coordinates"}
        seg["transport"] = transport
        segments.append(seg)

    return {"slots": slots, "segments": segments, "transports": transports}
