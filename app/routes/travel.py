from typing import Annotated

from fastapi import APIRouter, Depends, Response, UploadFile

from app.dependencies import Trips
from app.schemas import (
    BookingData,
    BookingOut,
    FileInfo,
    Id,
    Page,
    PassengerData,
    PassengerOut,
)

router = APIRouter(tags=["Мои поездки"])
Pagination = Annotated[Page, Depends()]


@router.get("/passengers", response_model=list[PassengerOut])
async def passengers(service: Trips, page: Pagination):
    return await service.list_passengers(page)


@router.get("/passengers/{pk}", response_model=PassengerOut)
async def passenger(pk: Id, service: Trips):
    return await service.passenger(pk)


@router.post("/passengers", response_model=PassengerOut, status_code=201)
async def create_passenger(data: PassengerData, service: Trips):
    return await service.save_passenger(data)


@router.put("/passengers/{pk}", response_model=PassengerOut)
async def update_passenger(pk: Id, data: PassengerData, service: Trips):
    return await service.save_passenger(data, pk)


@router.delete("/passengers/{pk}", status_code=204)
async def delete_passenger(pk: Id, service: Trips):
    await service.delete_passenger(pk)


@router.get("/bookings", response_model=list[BookingOut])
async def bookings(service: Trips, page: Pagination, flight_id: Id | None = None):
    return await service.list_bookings(page, flight_id)


@router.get("/bookings/{pk}", response_model=BookingOut)
async def booking(pk: Id, service: Trips):
    return await service.booking(pk)


@router.post("/bookings", response_model=BookingOut, status_code=201)
async def reserve(data: BookingData, service: Trips):
    return await service.reserve(data)


@router.put("/bookings/{pk}", response_model=BookingOut)
async def change_seat(pk: Id, data: BookingData, service: Trips):
    return await service.reserve(data, pk)


@router.delete("/bookings/{pk}", status_code=204)
async def cancel(pk: Id, service: Trips):
    await service.cancel(pk)


@router.post("/bookings/{pk}/boarding-pass", response_model=FileInfo)
async def upload(pk: Id, file: UploadFile, service: Trips):
    return await service.upload(pk, file)


@router.get(
    "/bookings/{pk}/boarding-pass",
    response_class=Response,
    responses={
        200: {
            "content": {
                "application/pdf": {"schema": {"type": "string", "format": "binary"}}
            }
        }
    },
)
async def download(pk: Id, service: Trips):
    return Response(
        await service.download(pk),
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="pass-{pk}.pdf"',
            "Cache-Control": "no-store",
        },
    )
