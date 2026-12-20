from datetime import UTC, datetime

import httpx

from app.errors import IntegrationError
from app.models import Airport
from app.schemas import Weather


class OpenMeteo:
    def __init__(self, client: httpx.AsyncClient, url: str):
        self.client = client
        self.url = url

    async def current(self, airport: Airport) -> Weather:
        try:
            response = await self.client.get(
                self.url,
                params={
                    "latitude": airport.latitude,
                    "longitude": airport.longitude,
                    "current": "temperature_2m,wind_speed_10m",
                    "timezone": "UTC",
                },
            )
            response.raise_for_status()
            current = response.json()["current"]
            return Weather(
                airport=airport.iata,
                observed_at=datetime.fromisoformat(current["time"]).replace(tzinfo=UTC),
                temperature_c=current["temperature_2m"],
                wind_kmh=current["wind_speed_10m"],
            )
        except (httpx.HTTPError, KeyError, TypeError, ValueError) as exc:
            raise IntegrationError("Open-Meteo") from exc
