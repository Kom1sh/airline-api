from datetime import datetime
from typing import Generic, TypeVar

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Airport, Base, Booking, Flight, Passenger, PendingDeletion, User
from app.schemas import FlightSearch, Page

T = TypeVar("T", bound=Base)


class Repository(Generic[T]):
    model: type[T]

    def __init__(self, session: AsyncSession):
        self.db = session

    async def get(self, pk: int, *, lock=False) -> T | None:
        return await self.db.get(
            self.model, pk, with_for_update=lock, populate_existing=lock
        )

    async def save(self, item: T) -> T:
        self.db.add(item)
        # После flush уже есть id. Транзакция закроется в конце запроса.
        await self.db.flush()
        return item

    async def delete(self, item: T):
        await self.db.delete(item)
        await self.db.flush()

    async def _list(self, query, page: Page):
        result = await self.db.scalars(
            query.order_by(self.model.id).limit(page.limit).offset(page.offset)
        )
        return result.all()


class Users(Repository[User]):
    model = User

    async def by_email(self, email: str, *, lock=False):
        stmt = select(User).where(User.email == email)
        return await self.db.scalar(stmt.with_for_update() if lock else stmt)


class Airports(Repository[Airport]):
    model = Airport

    async def list(self, page: Page, city: str | None):
        query = select(Airport)
        if city:
            query = query.where(func.lower(Airport.city) == city.lower())
        return await self._list(query, page)


class Flights(Repository[Flight]):
    model = Flight

    async def search(self, filters: FlightSearch, now: datetime):
        # LEFT JOIN оставляет в выдаче и те рейсы, на которые ещё никто не записался.
        counts = (
            select(Booking.flight_id, func.count().label("taken"))
            .group_by(Booking.flight_id)
            .subquery()
        )
        taken = func.coalesce(counts.c.taken, 0)
        query = select(Flight, taken).outerjoin(counts, Flight.id == counts.c.flight_id)
        for column, value in [
            (Flight.number, filters.number),
            (Flight.origin_id, filters.origin_id),
            (Flight.destination_id, filters.destination_id),
        ]:
            if value is not None:
                query = query.where(column == value)
        if filters.departure_from:
            query = query.where(Flight.departure >= filters.departure_from)
        if filters.departure_to:
            query = query.where(Flight.departure < filters.departure_to)
        if filters.only_available:
            query = query.where(Flight.capacity > taken, Flight.departure > now)
        result = await self.db.execute(
            query.order_by(Flight.departure, Flight.id)
            .limit(filters.limit)
            .offset(filters.offset)
        )
        return result.all()


class Passengers(Repository[Passenger]):
    model = Passenger

    async def list(self, page: Page, owner: int):
        return await self._list(
            select(Passenger).where(Passenger.user_id == owner), page
        )


class Bookings(Repository[Booking]):
    model = Booking

    async def list(self, page: Page, owner: int, flight_id: int | None):
        query = select(Booking).join(Passenger).where(Passenger.user_id == owner)
        if flight_id:
            query = query.where(Booking.flight_id == flight_id)
        return await self._list(query, page)

    async def for_owner(self, pk: int, owner: int, *, lock=False):
        query = (
            select(Booking)
            .join(Passenger)
            .where(Booking.id == pk, Passenger.user_id == owner)
        )
        if lock:
            query = query.with_for_update(of=Booking)
        return await self.db.scalar(query)

    async def count_for_flight(self, flight_id: int) -> int:
        query = select(func.count(Booking.id)).where(Booking.flight_id == flight_id)
        return await self.db.scalar(query)

    async def occupied_seats(self, flight_id: int) -> set[int]:
        query = select(Booking.seat).where(Booking.flight_id == flight_id)
        return set(await self.db.scalars(query))

    async def conflicts(
        self, flight_id: int, passenger_id: int, seat: int, exclude_id: int | None
    ):
        # Совпасть могут максимум две записи — по месту и по пассажиру.
        query = select(Booking).where(
            Booking.flight_id == flight_id,
            or_(Booking.passenger_id == passenger_id, Booking.seat == seat),
        )
        if exclude_id is not None:
            query = query.where(Booking.id != exclude_id)
        return (await self.db.scalars(query)).all()

    async def has_passenger(self, passenger_id: int):
        return (
            await self.db.scalar(
                select(Booking.id).where(Booking.passenger_id == passenger_id).limit(1)
            )
            is not None
        )

    def detach_pdf(self, booking: Booking):
        # Если транзакция откатится, запись об удалении тоже исчезнет.
        if booking.pdf_key:
            self.db.add(PendingDeletion(key=booking.pdf_key))
            booking.pdf_key = None
