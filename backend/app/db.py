from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase, AsyncIOMotorGridFSBucket
from pymongo.errors import ConnectionFailure, OperationFailure

from .config import get_settings

_client: AsyncIOMotorClient | None = None


def get_client() -> AsyncIOMotorClient:
    global _client
    if _client is None:
        _client = AsyncIOMotorClient(get_settings().mongo_uri, serverSelectionTimeoutMS=4000, tz_aware=True)
    return _client


def get_db() -> AsyncIOMotorDatabase:
    return get_client()[get_settings().mongo_db]


def get_bucket() -> AsyncIOMotorGridFSBucket:
    """GridFS bucket holding the (resized) receipt images."""
    return AsyncIOMotorGridFSBucket(get_db(), bucket_name="receipts")


def outage(e: BaseException) -> str | None:
    """Why the database cannot be used at all, in words for the log; None for any other error."""
    if isinstance(e, OperationFailure) and e.code in (18, 8000):  # 8000: Atlas' own code for a refused login
        return "it refused the user name or password in MONGO_URI"
    if isinstance(e, ConnectionFailure):
        # one server of the cluster can report the refused login inside a timeout
        return "it refused the user name or password in MONGO_URI" if "bad auth" in str(e) else "it cannot be reached"
    return None


async def close_client() -> None:
    global _client
    if _client is not None:
        _client.close()
        _client = None


async def ensure_indexes() -> None:
    db = get_db()
    await db.users.create_index("email", unique=True)
    # ledger listing / month filters / aggregations all start with user_id + date
    await db.expenses.create_index([("user_id", 1), ("date", -1)])
    await db.expenses.create_index([("user_id", 1), ("category", 1), ("date", -1)])
    await db.expenses.create_index([("user_id", 1), ("merchant_key", 1)])
    await db.budgets.create_index([("user_id", 1), ("category", 1)], unique=True)
    await db.merchant_overrides.create_index([("user_id", 1), ("merchant_key", 1)], unique=True)
    await db.category_feedback.create_index([("created_at", -1)])
    await db.recurring.create_index([("user_id", 1), ("next_date", 1)])
    await db.password_resets.create_index("expires_at", expireAfterSeconds=0)  # MongoDB deletes expired links
    await db["receipts.files"].create_index([("metadata.user_id", 1)])
