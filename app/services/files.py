import logging
from uuid import uuid4

from app.adapters.storage import S3Storage
from app.repositories.files import FileQueue

logger = logging.getLogger("uvicorn.error")


class PassFiles:
    def __init__(self, storage: S3Storage, queue: FileQueue):
        self.storage = storage
        self.queue = queue
        self.uploaded_key: str | None = None
        self.changed = False

    async def upload(self, data: bytes) -> str:
        # Старый талон должен открываться до тех пор, пока БД не приняла новый.
        self.uploaded_key = f"passes/{uuid4().hex}.pdf"
        await self.storage.put(self.uploaded_key, data)
        self.changed = True
        return self.uploaded_key

    async def cleanup(self, *, rolled_back=False):
        try:
            if rolled_back and self.uploaded_key:
                await self.queue.discard_unused_upload(self.uploaded_key)
            async with self.queue.batch() as keys:
                for key in keys:
                    await self.storage.remove(key)
        except Exception as exc:  # noqa: BLE001
            # Ошибка очистки не должна менять результат уже завершённой операции.
            logger.warning("Не удалось очистить S3 (%s)", type(exc).__name__)
