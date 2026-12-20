from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(unique=True)
    password_hash: Mapped[str]
    admin: Mapped[bool] = mapped_column(default=False)
    version: Mapped[int] = mapped_column(default=0)
    refresh_id: Mapped[str | None]


class Airport(Base):
    __tablename__ = "airports"
    id: Mapped[int] = mapped_column(primary_key=True)
    iata: Mapped[str] = mapped_column(unique=True)
    name: Mapped[str]
    city: Mapped[str]
    latitude: Mapped[float]
    longitude: Mapped[float]


class Flight(Base):
    __tablename__ = "flights"
    __table_args__ = (
        UniqueConstraint("number", "departure"),
        CheckConstraint("origin_id <> destination_id"),
        CheckConstraint("arrival > departure"),
        CheckConstraint("capacity > 0"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    number: Mapped[str]
    origin_id: Mapped[int] = mapped_column(ForeignKey("airports.id"), index=True)
    destination_id: Mapped[int] = mapped_column(ForeignKey("airports.id"), index=True)
    departure: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    arrival: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    capacity: Mapped[int]


class Passenger(Base):
    __tablename__ = "passengers"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    full_name: Mapped[str]


class Booking(Base):
    __tablename__ = "bookings"
    __table_args__ = (
        UniqueConstraint("flight_id", "seat"),
        UniqueConstraint("flight_id", "passenger_id"),
        CheckConstraint("seat > 0"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    flight_id: Mapped[int] = mapped_column(ForeignKey("flights.id"))
    passenger_id: Mapped[int] = mapped_column(ForeignKey("passengers.id"), index=True)
    seat: Mapped[int]
    pdf_key: Mapped[str | None]


class PendingDeletion(Base):
    """Файлы, которые нужно удалить после фиксации изменений в БД."""

    __tablename__ = "pending_deletions"
    key: Mapped[str] = mapped_column(primary_key=True)
