"""
Looks up the current outdoor temperature and maps it to a
ClothingItem.WeatherBand (HOT/MILD/COLD) for filtering outfit suggestions.

Uses Open-Meteo (https://open-meteo.com) -- free, no API key required,
good fit for a project like this. If you'd rather use a key-based service
(OpenWeatherMap, WeatherAPI, etc.) later for more detail (humidity, rain,
etc.), swap the implementation of get_current_temperature_f(); everything
downstream just consumes a WeatherBand string.

Location is currently a fixed fallback (DEFAULT_WEATHER_LAT/LON in
settings.py, defaulted to McAllen, TX) since there's no per-user location
yet -- pass lat/lon explicitly once the app collects that.
"""

from __future__ import annotations

import logging
from datetime import datetime

import requests
from django.conf import settings

from closet.models import ClothingItem

logger = logging.getLogger(__name__)

OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"
GEOCODE_URL = "https://geocoding-api.open-meteo.com/v1/search"

# Starting thresholds -- tune these against how your actual closet items
# get tagged (see closet/tagging.py's _WEATHER_PROMPTS).
HOT_THRESHOLD_F = 75
MILD_THRESHOLD_F = 50


def get_current_temperature_f(lat: float | None = None, lon: float | None = None) -> float | None:
    """Fetch the current temperature in Fahrenheit. Returns None on failure
    (network error, API down, etc.) so callers can fail open rather than
    crash outfit suggestions over a weather lookup."""
    lat = lat if lat is not None else getattr(settings, "DEFAULT_WEATHER_LAT", 26.2034)
    lon = lon if lon is not None else getattr(settings, "DEFAULT_WEATHER_LON", -98.2300)

    try:
        resp = requests.get(
            OPEN_METEO_URL,
            params={
                "latitude": lat,
                "longitude": lon,
                "current": "temperature_2m",
                "temperature_unit": "fahrenheit",
            },
            timeout=5,
        )
        resp.raise_for_status()
        return resp.json()["current"]["temperature_2m"]
    except Exception:
        logger.exception("Failed to fetch current weather from Open-Meteo")
        return None


def temperature_to_band(temp_f: float) -> str:
    if temp_f >= HOT_THRESHOLD_F:
        return ClothingItem.WeatherBand.HOT
    if temp_f >= MILD_THRESHOLD_F:
        return ClothingItem.WeatherBand.MILD
    return ClothingItem.WeatherBand.COLD


def get_current_weather_band(lat: float | None = None, lon: float | None = None) -> str | None:
    """Returns a WeatherBand string, or None if the lookup failed (caller
    should treat None the same as "no weather filter applied")."""
    temp_f = get_current_temperature_f(lat, lon)
    if temp_f is None:
        return None
    return temperature_to_band(temp_f)


def get_weather_band_at(when: datetime, lat: float | None = None, lon: float | None = None) -> str | None:
    """
    Forecast WeatherBand for a specific local date/time (e.g. "tomorrow 7pm").
    Open-Meteo forecasts roughly 16 days ahead; anything outside that range,
    or any lookup failure, returns None (caller applies no weather filter).
    `when` is a wall-clock time at the forecast location (only its date and
    hour are used).
    """
    lat = lat if lat is not None else getattr(settings, "DEFAULT_WEATHER_LAT", 26.2034)
    lon = lon if lon is not None else getattr(settings, "DEFAULT_WEATHER_LON", -98.2300)

    try:
        resp = requests.get(
            OPEN_METEO_URL,
            params={
                "latitude": lat,
                "longitude": lon,
                "hourly": "temperature_2m",
                "temperature_unit": "fahrenheit",
                # "auto" = hours are reported in the *location's* local time,
                # so "7pm in New York" matches 7pm New York time.
                "timezone": "auto",
                "forecast_days": 16,
            },
            timeout=5,
        )
        resp.raise_for_status()
        hourly = resp.json()["hourly"]
        key = when.strftime("%Y-%m-%dT%H:00")
        idx = hourly["time"].index(key)
        return temperature_to_band(hourly["temperature_2m"][idx])
    except Exception:
        logger.exception("Failed to fetch forecast weather from Open-Meteo")
        return None


def search_places(query: str, count: int = 5) -> list[dict]:
    """
    Search Open-Meteo's free geocoding API for places matching `query`.
    Returns [{"label", "lat", "lon"}], e.g.
    {"label": "New York, New York, United States", "lat": 40.71, "lon": -74.0}.
    Needs 3+ characters (shorter queries only match exact names). Returns []
    on failure so callers just see "no matches".
    """
    query = (query or "").strip()
    if len(query) < 3:
        return []
    try:
        resp = requests.get(
            GEOCODE_URL,
            params={"name": query, "count": count, "language": "en", "format": "json"},
            timeout=5,
        )
        resp.raise_for_status()
        results = resp.json().get("results") or []
    except Exception:
        logger.exception("Failed to search places for %r", query)
        return []

    places, seen = [], set()
    for r in results:
        parts = [r.get("name"), r.get("admin1"), r.get("country")]
        label = ", ".join(dict.fromkeys(p for p in parts if p))  # no repeats
        if not label or label in seen:
            continue
        seen.add(label)
        places.append({"label": label, "lat": r["latitude"], "lon": r["longitude"]})
    return places


def geocode_location(name: str) -> dict | None:
    """
    Resolve a typed place name (e.g. "New York City", "Paris") to the best
    match: {"lat", "lon", "label"} or None. If the full name finds nothing,
    simpler versions are tried ("New York City" -> "New York",
    "Austin, TX" -> "Austin").
    """
    name = (name or "").strip()
    if not name:
        return None

    candidates = [name]
    if "," in name:
        candidates.append(name.split(",")[0].strip())
    for suffix in (" city", " county"):
        if name.lower().endswith(suffix):
            candidates.append(name[: -len(suffix)].strip())

    for candidate in dict.fromkeys(c for c in candidates if c):
        places = search_places(candidate, count=1)
        if places:
            p = places[0]
            return {"lat": p["lat"], "lon": p["lon"], "label": p["label"]}
    return None


def resolve_forecast(
    when: datetime,
    location_name: str | None = None,
    lat: float | None = None,
    lon: float | None = None,
) -> dict:
    """
    Forecast WeatherBand for `when` at `location_name` (default location if
    blank). Always returns {"band", "location", "note"}: `band` is None when
    no weather filter can be applied, and `note` then says why, so the UI
    can tell the user instead of silently ignoring their choice.
    """
    label = None
    if lat is not None and lon is not None:
        # An exact place already picked from the autocomplete list.
        label = location_name
    elif location_name:
        lat = lon = None
        place = geocode_location(location_name)
        if place is None:
            return {
                "band": None,
                "location": None,
                "note": f"Couldn't find a place called \u201c{location_name}\u201d, so weather wasn't applied.",
            }
        lat, lon, label = place["lat"], place["lon"], place["label"]

    band = get_weather_band_at(when, lat, lon)
    note = None
    if band is None:
        note = "No forecast available for that date and place (forecasts only go about 16 days ahead)."
    return {"band": band, "location": label, "note": note}
