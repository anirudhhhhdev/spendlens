"""Create or reset the DEMO account now (development and end-to-end tests).

    python -m scripts.seed
Login: demo@spendlens.app / demo1234. In normal use nobody needs this: the app refreshes the demo account
by itself when it is entered (app/services/demo.py). All of it is made-up data.
"""
import asyncio

from app.config import get_settings
from app.db import close_client, ensure_indexes, get_db
from app.services import demo


async def main() -> None:
    db = get_db()
    await ensure_indexes()
    await db.users.update_one({"email": demo.EMAIL}, {"$unset": {"demo_seeded_at": "", "demo_reset_started": ""}})

    class Later(list):
        def add_task(self, fn, *args):
            self.append((fn, args))

    later = Later()
    user = await demo.enter(later)
    for fn, args in later:
        await fn(*args)
    n = await db.expenses.count_documents({"user_id": user["_id"]})
    print(f"seeded {n} DEMO expenses for {demo.EMAIL} / {demo.PASSWORD} in db '{get_settings().mongo_db}'")
    await close_client()


if __name__ == "__main__":
    asyncio.run(main())
