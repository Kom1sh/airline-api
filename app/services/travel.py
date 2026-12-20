from datetime import UTC, datetime
from uuid import uuid4

from fastapi import UploadFile

from app.adapters.storage import S3Storage
from app.errors import ApiError, Conflict, NotFound
from app.models import Booking, Passenger
from app.repositories.store import Bookings, Passengers
from app.schemas import BookingData, FileInfo, Page, PassengerData
from app.services.catalog import Catalog

PDF_LIMIT = 5 * 1024 * 1024


class Travel:
    def __init__(
        self,
        owner: int,
        passengers: Passengers,
        bookings: Bookings,
        catalog: Catalog,
        storage: S3Storage,
    ):
        self.owner = owner
        self.passengers = passengers
        self.bookings = bookings
        self.catalog = catalog
        self.storage = storage

    async def list_passengers(self, page: Page):
        return await self.passengers.list(page, self.owner)

    async def passenger(self, pk: int, *, lock=False):
        passenger = await self.passengers.get(pk, lock=lock)
        if not passenger or passenger.user_id != self.owner:
            raise NotFound("passenger")
        return passenger

    async def save_passenger(self, data: PassengerData, pk: int | None = None):
        passenger = (
            await self.passenger(pk, lock=True) if pk else Passenger(user_id=self.owner)
        )
        if pk and await self.bookings.has_passenger(pk):
            raise Conflict("Нельзя менять данные пассажира с бронированием")
        passenger.full_name = data.full_name
        return await self.passengers.save(passenger)

    async def delete_passenger(self, pk: int):
        await self.passengers.delete(await self.passenger(pk, lock=True))

    async def list_bookings(self, page: Page, flight_id: int | None):
        return await self.bookings.list(page, self.owner, flight_id)

    async def booking(self, pk: int, *, lock=False):
        booking = await self.bookings.get(pk, lock=lock)
        if not booking:
            raise NotFound("booking")
        await self.passenger(booking.passenger_id)
        return booking

    async def reserve(self, data: BookingData, pk: int | None = None):
        # Serialize reservations for this flight, including changes to capacity.
        flight = await self.catalog.flight(data.flight_id, lock=True)
        booking = await self.booking(pk, lock=True) if pk else Booking()
        if pk and (booking.flight_id, booking.passenger_id) != (
            data.flight_id,
            data.passenger_id,
        ):
            raise Conflict("Для смены рейса или пассажира оформите новую бронь")
        await self.passenger(data.passenger_id, lock=True)
        if flight.departure <= datetime.now(UTC):
            raise Conflict("Регистрация на рейс закрыта")
        if data.seat > flight.capacity:
            raise Conflict("Такого места в самолёте нет")
        for other in await self.bookings.for_flight(flight.id):
            if other.id == pk:
                continue
            if other.passenger_id == data.passenger_id:
                raise Conflict("Пассажир уже зарегистрирован на рейс")
            if other.seat == data.seat:
                raise Conflict("Место уже занято")
        if booking.pdf_key and booking.seat != data.seat:
            await self.storage.remove(booking.pdf_key)
            booking.pdf_key = None
        booking.flight_id = data.flight_id
        booking.passenger_id = data.passenger_id
        booking.seat = data.seat
        return await self.bookings.save(booking)

    async def cancel(self, pk: int):
        booking = await self.booking(pk, lock=True)
        if booking.pdf_key:
            await self.storage.remove(booking.pdf_key)
        await self.bookings.delete(booking)

    async def upload(self, pk: int, file: UploadFile):
        booking = await self.booking(pk, lock=True)
        data = await file.read(PDF_LIMIT + 1)
        if len(data) > PDF_LIMIT:
            raise ApiError(413, "file_too_large", "Лимит файла 5 МиБ")
        if (
            file.content_type != "application/pdf"
            or not data.startswith(b"%PDF-")
            or not data.rstrip().endswith(b"%%EOF")
        ):
            raise ApiError(415, "invalid_pdf", "Нужен файл PDF")
        key = booking.pdf_key or f"passes/{uuid4().hex}.pdf"
        await self.storage.put(key, data)
        booking.pdf_key = key
        await self.bookings.save(booking)
        return FileInfo(booking_id=pk, size=len(data))

    async def download(self, pk: int):
        booking = await self.booking(pk)
        if not booking.pdf_key:
            raise NotFound("boarding_pass")
        return await self.storage.read(booking.pdf_key)
