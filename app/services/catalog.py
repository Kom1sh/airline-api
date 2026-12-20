from datetime import UTC, datetime

from app.adapters.weather import OpenMeteo
from app.errors import ApiError, Conflict, NotFound
from app.models import Airport, Flight
from app.repositories.store import Airports, Bookings, Flights
from app.schemas import AirportData, FlightData, FlightOut, FlightSearch, Page


class Catalog:
    def __init__(self, airports: Airports, flights: Flights, bookings: Bookings):
        self.airports = airports
        self.flights = flights
        self.bookings = bookings

    async def airport(self, pk: int):
        airport = await self.airports.get(pk)
        if airport is None:
            raise NotFound("airport")
        return airport

    async def list_airports(self, page: Page, city: str | None):
        return await self.airports.list(page, city)

    async def save_airport(self, data: AirportData, pk: int | None = None):
        airport = await self.airport(pk) if pk else Airport()
        for field, value in data.model_dump().items():
            setattr(airport, field, value)
        return await self.airports.save(airport)

    async def delete_airport(self, pk: int):
        await self.airports.delete(await self.airport(pk))

    async def flight(self, pk: int, *, lock=False):
        flight = await self.flights.get(pk, lock=lock)
        if flight is None:
            raise NotFound("flight")
        return flight

    @staticmethod
    def describe(flight: Flight, taken: int):
        # После вылета свободные кресла уже нельзя забронировать.
        available = (
            flight.capacity - taken if flight.departure > datetime.now(UTC) else 0
        )
        return FlightOut(
            id=flight.id,
            number=flight.number,
            origin_id=flight.origin_id,
            destination_id=flight.destination_id,
            departure=flight.departure,
            arrival=flight.arrival,
            capacity=flight.capacity,
            available=available,
        )

    async def detail(self, pk: int):
        flight = await self.flight(pk)
        return self.describe(flight, await self.bookings.count_for_flight(pk))

    async def free_seats(self, pk: int) -> list[int]:
        flight = await self.flight(pk)
        if flight.departure <= datetime.now(UTC):
            return []
        occupied = await self.bookings.occupied_seats(pk)
        return [seat for seat in range(1, flight.capacity + 1) if seat not in occupied]

    async def search(self, filters: FlightSearch):
        if (
            filters.departure_from
            and filters.departure_to
            and filters.departure_from >= filters.departure_to
        ):
            raise ApiError(
                422, "invalid_range", "Начало периода должно быть раньше конца"
            )
        rows = await self.flights.search(filters, datetime.now(UTC))
        return [self.describe(flight, taken) for flight, taken in rows]

    async def save_flight(self, data: FlightData, pk: int | None = None):
        flight = await self.flight(pk, lock=True) if pk else Flight()
        if pk and await self.bookings.count_for_flight(pk):
            raise Conflict("Нельзя менять рейс с бронированиями")
        if data.departure <= datetime.now(UTC):
            raise Conflict("Вылет должен быть в будущем")
        await self.airport(data.origin_id)
        await self.airport(data.destination_id)
        for field, value in data.model_dump().items():
            setattr(flight, field, value)
        return self.describe(await self.flights.save(flight), 0)

    async def delete_flight(self, pk: int):
        await self.flights.delete(await self.flight(pk, lock=True))

    async def weather(self, pk: int, provider: OpenMeteo):
        flight = await self.flight(pk)
        return await provider.current(await self.airport(flight.destination_id))
