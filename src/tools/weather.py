"""
L3 — Weather Data Tool (Exact Match | TTL = 300s)

Fetches live weather data for a city using the Open-Meteo API.
Decorated with @adaptive_cache(match_mode="exact", ttl=300.0).
"""

from __future__ import annotations

from typing import Any

import httpx

from src.tools import cache

_WMO_CODES = {
    0: "Clear sky",
    1: "Mainly clear",
    2: "Partly cloudy",
    3: "Overcast",
    45: "Fog",
    51: "Light drizzle",
    61: "Light rain",
    63: "Moderate rain",
    65: "Heavy rain",
    71: "Snow",
    80: "Rain showers",
    95: "Thunderstorm",
}


@cache(ttl=300.0, match_mode="exact")
def get_weather(city: str) -> dict[str, Any]:
    """Get live weather data (temperature, humidity, wind, condition) for a city."""
    geo = httpx.get(
        "https://geocoding-api.open-meteo.com/v1/search",
        params={"name": city.strip(), "count": 1},
        timeout=10.0,
    )
    geo.raise_for_status()
    results = geo.json().get("results") or []
    if not results:
        return {"error": f"City '{city}' not found."}

    place = results[0]
    weather = httpx.get(
        "https://api.open-meteo.com/v1/forecast",
        params={
            "latitude": place["latitude"],
            "longitude": place["longitude"],
            "current": "temperature_2m,relative_humidity_2m,wind_speed_10m,weather_code",
        },
        timeout=10.0,
    )
    weather.raise_for_status()
    current = weather.json().get("current", {})
    code = current.get("weather_code")

    return {
        "city": place.get("name", city),
        "country": place.get("country", ""),
        "temperature_c": current.get("temperature_2m"),
        "humidity_percent": current.get("relative_humidity_2m"),
        "wind_kmh": current.get("wind_speed_10m"),
        "condition": _WMO_CODES.get(code, f"Code {code}"),
    }

if __name__ == "__main__":
    print(get_weather("Mumbai"))
