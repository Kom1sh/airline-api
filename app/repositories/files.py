from contextlib import asynccontextmanager

from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.models import Booking, PendingDeletion


class FileQueue:
    def __init__(self, sessions: async_sessionmaker):
        self.sessions = sessions

    async def discard_unused_upload(self, key: str):
        # При обрыве связи в момент commit неизвестно, успела ли БД сохранить бронь.
        # Перед удалением нового файла проверяем это в отдельной транзакции.
        async with self.sessions.begin() as db:
            used = await db.scalar(select(Booking.id).where(Booking.pdf_key == key))
            if used is None:
                db.add(PendingDeletion(key=key))

    @asynccontextmanager
    async def batch(self):
        async with self.sessions.begin() as db:
            query = select(PendingDeletion).limit(20).with_for_update(skip_locked=True)
            files = (await db.scalars(query)).all()
            yield [file.key for file in files]
            # При ошибке S3 до этой строки не дойдём. Задания останутся в БД.
            for file in files:
                await db.delete(file)
