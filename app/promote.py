"""Даёт зарегистрированному пользователю право менять расписание."""

import argparse
import asyncio

from app.repositories.database import engine, sessions
from app.repositories.store import Users


async def promote(email: str):
    try:
        async with sessions.begin() as session:
            repo = Users(session)
            user = await repo.by_email(email.lower(), lock=True)
            if not user:
                raise SystemExit("Сначала зарегистрируйте пользователя")
            user.admin = True
            await repo.save(user)
    finally:
        await engine.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("email")
    asyncio.run(promote(parser.parse_args().email))
