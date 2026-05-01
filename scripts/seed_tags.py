import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.api.v1.endpoints.tags import seed_taxonomy
from backend.db.session import AsyncSessionLocal, init_db


async def main() -> None:
    await init_db()
    async with AsyncSessionLocal() as session:
        result = await seed_taxonomy(session)
    print(result)


if __name__ == "__main__":
    asyncio.run(main())
