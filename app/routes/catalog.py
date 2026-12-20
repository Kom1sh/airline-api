from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.dependencies import Forecast, Schedule, admin, identity
from app.schemas import (
    AirportData,
    AirportOut,
    FlightData,
    FlightOut,
    FlightSearch,
    Id,
    Page,
    Weather,
)

router = APIRouter(tags=["Расписание"], dependencies=[Depends(identity)])
staff = [Depends(admin)]


@router.get("/airports", response_model=list[AirportOut])
async def airports(
    service: Schedule, page: Annotated[Page, Depends()], city: str | None = None
):
    return await service.list_airports(page, city)


@router.get("/airports/{pk}", response_model=AirportOut)
async def airport(pk: Id, service: Schedule):
    return await service.airport(pk)


@router.post(
    "/airports", dependencies=staff, status_code=201, response_model=AirportOut
)
async def create_airport(data: AirportData, service: Schedule):
    return await service.save_airport(data)


@router.put("/airports/{pk}", dependencies=staff, response_model=AirportOut)
async def update_airport(pk: Id, data: AirportData, service: Schedule):
    return await service.save_airport(data, pk)


@router.delete("/airports/{pk}", dependencies=staff, status_code=204)
async def delete_airport(pk: Id, service: Schedule):
    await service.delete_airport(pk)


@router.get("/flights", response_model=list[FlightOut])
async def search_flights(filters: Annotated[FlightSearch, Query()], service: Schedule):
    return await service.search(filters)


@router.get("/flights/{pk}", response_model=FlightOut)
async def flight(pk: Id, service: Schedule):
    return await service.detail(pk)


@router.get(
    "/flights/{pk}/seats", response_model=list[int], summary="Свободные места на рейсе"
)
async def free_seats(pk: Id, service: Schedule):
    return await service.free_seats(pk)


@router.get("/flights/{pk}/weather", response_model=Weather)
async def destination_weather(pk: Id, service: Schedule, provider: Forecast):
    return await service.weather(pk, provider)


@router.post("/flights", dependencies=staff, status_code=201, response_model=FlightOut)
async def create_flight(data: FlightData, service: Schedule):
    return await service.save_flight(data)


@router.put("/flights/{pk}", dependencies=staff, response_model=FlightOut)
async def update_flight(pk: Id, data: FlightData, service: Schedule):
    return await service.save_flight(data, pk)


@router.delete("/flights/{pk}", dependencies=staff, status_code=204)
async def delete_flight(pk: Id, service: Schedule):
    await service.delete_flight(pk)
