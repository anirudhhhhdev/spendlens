import logging
from datetime import UTC, datetime, timedelta

import bcrypt
import jwt
from bson import ObjectId
from bson.errors import InvalidId
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pymongo.errors import PyMongoError

from .config import get_settings
from .db import get_db
from .services import recurring

log = logging.getLogger("spendlens")
bearer = HTTPBearer(auto_error=False)


PASSWORD_MIN_CHARS = 8
PASSWORD_MAX_BYTES = 72  # bcrypt only uses the first 72 bytes and bcrypt >= 5 raises on longer input


def check_new_password(v: str) -> str:
    """Rule for any password a user sets (sign-up, change). Length is counted in UTF-8 bytes for the
    upper limit, because that is what bcrypt sees: 18 emoji are already 72 bytes."""
    if len(v) < PASSWORD_MIN_CHARS:
        raise ValueError(f"Password must be at least {PASSWORD_MIN_CHARS} characters")
    if len(v.encode("utf-8")) > PASSWORD_MAX_BYTES:
        raise ValueError(f"Password must be at most {PASSWORD_MAX_BYTES} bytes (about 72 letters or digits; "
                         "emoji and accented letters take 2-4 bytes each)")
    return v


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode()


def verify_password(password: str, hashed: str) -> bool:
    """False for a wrong password, a password bcrypt refuses (over 72 bytes) or a malformed hash."""
    try:
        return bcrypt.checkpw(password.encode("utf-8"), hashed.encode())
    except ValueError:
        return False


def create_token(user: dict) -> str:
    """`ver` is the user's token_version when the token was issued. Raising the version in the database
    (log out everywhere, password change) makes every older token invalid at once (A10)."""
    s = get_settings()
    exp = datetime.now(UTC) + timedelta(minutes=s.jwt_expire_minutes)
    return jwt.encode({"sub": str(user["_id"]), "ver": user.get("token_version", 0), "exp": exp},
                      s.jwt_secret, algorithm="HS256")


def _bad_session() -> HTTPException:
    return HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired session")


async def current_user(creds: HTTPAuthorizationCredentials | None = Depends(bearer)) -> dict:
    """401 only when the token itself is missing, invalid or no longer valid. A database outage is a
    503: the frontend signs the user out on 401, which is the wrong reaction to a server problem."""
    if creds is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated")
    try:
        payload = jwt.decode(creds.credentials, get_settings().jwt_secret, algorithms=["HS256"])
        user_id = ObjectId(payload["sub"])
    except (jwt.PyJWTError, KeyError, TypeError, InvalidId):
        raise _bad_session()
    try:
        user = await get_db().users.find_one({"_id": user_id})
    except PyMongoError:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE,
                            "The database is not reachable right now. Try again in a minute.",
                            headers={"Retry-After": "30"})
    # tokens issued before versions existed have no "ver" and users without the field are at version 0
    if not user or payload.get("ver", 0) != user.get("token_version", 0):
        raise _bad_session()
    if recurring.is_due(user):
        try:
            await recurring.add_due(get_db(), user)
        except PyMongoError as e:  # the page still opens; the next request tries again
            log.error("recurring expenses not added: %s", type(e).__name__)
    return user


async def optional_user(creds: HTTPAuthorizationCredentials | None = Depends(bearer)) -> dict | None:
    """The signed-in user, or None (no token, bad token, database down). Never raises."""
    if creds is None:
        return None
    try:
        return await current_user(creds)
    except HTTPException:
        return None


def is_admin(user: dict | None) -> bool:
    admins = {e.strip().lower() for e in get_settings().admin_emails.split(",") if e.strip()}
    return bool(user) and user.get("email", "").lower() in admins
