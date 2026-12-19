from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from backend.settings import settings

# The schema is managed by Alembic (see alembic/), not created here.
# After changing a model:  alembic revision --autogenerate -m "..."  then  alembic upgrade head
engine = create_async_engine(settings.database_url)


async def get_session():
    # expire_on_commit=False: otherwise every object is expired on commit and reading
    # an attribute afterwards triggers a lazy load, which fails under asyncio (MissingGreenlet).
    async with AsyncSession(engine, expire_on_commit=False) as session:
        yield session

DBSession = Annotated[AsyncSession, Depends(get_session)]
