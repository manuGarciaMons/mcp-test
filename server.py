import httpx
from fastmcp import FastMCP

mcp = FastMCP(
    name="weather-mcp",
    instructions="Servidor MCP para consultar el clima actual y predicciones usando la API de Open-Meteo.",
)

GEOCODING_URL = "https://geocoding-api.open-meteo.com/v1/search"
WEATHER_URL = "https://api.open-meteo.com/v1/forecast"

WMO_CODES = {
    0: "Despejado", 1: "Mayormente despejado", 2: "Parcialmente nublado", 3: "Nublado",
    45: "Niebla", 48: "Niebla con escarcha",
    51: "Llovizna ligera", 53: "Llovizna moderada", 55: "Llovizna densa",
    61: "Lluvia ligera", 63: "Lluvia moderada", 65: "Lluvia intensa",
    71: "Nieve ligera", 73: "Nieve moderada", 75: "Nieve intensa",
    80: "Chubascos ligeros", 81: "Chubascos moderados", 82: "Chubascos violentos",
    95: "Tormenta", 96: "Tormenta con granizo", 99: "Tormenta con granizo intenso",
}


async def _get_coordinates(city: str) -> tuple[float, float, str]:
    """Resuelve el nombre de una ciudad a coordenadas lat/lon."""
    async with httpx.AsyncClient() as client:
        response = await client.get(
            GEOCODING_URL,
            params={"name": city, "count": 1, "language": "es"},
        )
        response.raise_for_status()
        data = response.json()

    if not data.get("results"):
        raise ValueError(f"No se encontró la ciudad: {city}")

    result = data["results"][0]
    name = f"{result['name']}, {result.get('country', '')}"
    return result["latitude"], result["longitude"], name


@mcp.tool()
async def get_current_weather(city: str) -> str:
    """
    Obtiene el clima actual de una ciudad: temperatura, sensación térmica,
    humedad, viento y descripción del estado del cielo.

    Args:
        city: Nombre de la ciudad (ej. "Madrid", "Buenos Aires", "Tokyo")
    """
    lat, lon, city_name = await _get_coordinates(city)

    async with httpx.AsyncClient() as client:
        response = await client.get(
            WEATHER_URL,
            params={
                "latitude": lat,
                "longitude": lon,
                "current": [
                    "temperature_2m",
                    "apparent_temperature",
                    "relative_humidity_2m",
                    "wind_speed_10m",
                    "weathercode",
                ],
                "timezone": "auto",
            },
        )
        response.raise_for_status()
        data = response.json()

    current = data["current"]
    code = current["weathercode"]
    description = WMO_CODES.get(code, f"Código {code}")

    return (
        f"Clima actual en {city_name}:\n"
        f"  Estado: {description}\n"
        f"  Temperatura: {current['temperature_2m']}°C "
        f"(sensación: {current['apparent_temperature']}°C)\n"
        f"  Humedad: {current['relative_humidity_2m']}%\n"
        f"  Viento: {current['wind_speed_10m']} km/h"
    )


@mcp.tool()
async def get_forecast(city: str, days: int = 5) -> str:
    """
    Obtiene la predicción del tiempo para los próximos días.

    Args:
        city: Nombre de la ciudad.
        days: Número de días a predecir (1-7). Por defecto 5.
    """
    if not 1 <= days <= 7:
        raise ValueError("El número de días debe estar entre 1 y 7.")

    lat, lon, city_name = await _get_coordinates(city)

    async with httpx.AsyncClient() as client:
        response = await client.get(
            WEATHER_URL,
            params={
                "latitude": lat,
                "longitude": lon,
                "daily": [
                    "temperature_2m_max",
                    "temperature_2m_min",
                    "weathercode",
                    "precipitation_sum",
                ],
                "forecast_days": days,
                "timezone": "auto",
            },
        )
        response.raise_for_status()
        data = response.json()

    daily = data["daily"]
    lines = [f"Predicción para {city_name} ({days} días):\n"]

    for i in range(days):
        date = daily["time"][i]
        code = daily["weathercode"][i]
        description = WMO_CODES.get(code, f"Código {code}")
        tmax = daily["temperature_2m_max"][i]
        tmin = daily["temperature_2m_min"][i]
        precip = daily["precipitation_sum"][i]

        lines.append(
            f"  {date}: {description} | "
            f"{tmin}°C – {tmax}°C | "
            f"Precipitación: {precip} mm"
        )

    return "\n".join(lines)


if __name__ == "__main__":
    mcp.run()
