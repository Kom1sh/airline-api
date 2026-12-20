from datetime import datetime
from typing import Annotated, Self

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    SecretStr,
    StringConstraints,
    field_validator,
    model_validator,
)

Id = Annotated[int, Field(gt=0, le=2147483647)]
Name = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=2, max_length=120)
]
Code = Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^[A-Z]{3}$")]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Output(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Page(BaseModel):
    limit: int = Field(20, ge=1, le=100)
    offset: int = Field(0, ge=0, le=2147483647)


class Credentials(Input):
    email: EmailStr
    password: SecretStr = Field(min_length=8, max_length=72)

    @field_validator("password")
    @classmethod
    def bcrypt_limit(cls, password: SecretStr):
        # У bcrypt лимит в байтах. Буква на кириллице в UTF-8 занимает два байта.
        if len(password.get_secret_value().encode()) > 72:
            raise ValueError("Максимум 72 байта UTF-8")
        return password


class Account(Output):
    id: int
    email: EmailStr
    admin: bool


class Refresh(Input):
    refresh_token: str = Field(min_length=1, max_length=2048)


class Tokens(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class AirportData(Input):
    iata: Code
    name: Name
    city: Name
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)


class AirportOut(AirportData, Output):
    id: int


class FlightData(Input):
    number: str = Field(pattern=r"^[A-Z0-9]{2,3}[0-9]{1,4}$")
    origin_id: Id
    destination_id: Id
    departure: AwareDatetime
    arrival: AwareDatetime
    capacity: int = Field(ge=1, le=1000)

    @model_validator(mode="after")
    def valid_route(self) -> Self:
        if self.origin_id == self.destination_id:
            raise ValueError("Выберите разные аэропорты")
        if self.arrival <= self.departure:
            raise ValueError("Прилёт должен быть позже вылета")
        return self


class FlightOut(FlightData, Output):
    id: int
    available: int


class FlightSearch(Page):
    origin_id: Id | None = None
    destination_id: Id | None = None
    number: str | None = Field(None, max_length=7)
    departure_from: AwareDatetime | None = None
    departure_to: AwareDatetime | None = None
    only_available: bool = False


class PassengerData(Input):
    full_name: Name


class PassengerOut(PassengerData, Output):
    id: int
    user_id: int


class BookingData(Input):
    flight_id: Id
    passenger_id: Id
    seat: int = Field(ge=1, le=1000)


class BookingOut(BookingData, Output):
    id: int


class Weather(BaseModel):
    airport: Code
    observed_at: datetime
    temperature_c: float
    wind_kmh: float


class FileInfo(BaseModel):
    booking_id: int
    size: int


class FieldError(BaseModel):
    field: str
    message: str


class ErrorDetails(BaseModel):
    code: str
    message: str
    fields: list[FieldError]


class ErrorResponse(BaseModel):
    error: ErrorDetails
    request_id: str
