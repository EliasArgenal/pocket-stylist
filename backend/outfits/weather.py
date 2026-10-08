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
    `when` is expected in settings.TIME_ZONE, which is also the timezone we
    ask Open-Meteo to report hours in.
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
                "timezone": settings.TIME_ZONE,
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
