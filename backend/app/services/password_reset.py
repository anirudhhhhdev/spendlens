"""Password reset by email.

The link holds a random token; the database only holds its SHA-256, so a leaked database opens no account.
A link works once, for 30 minutes, and stops working as soon as the password changes in any other way
(it remembers the user's token_version). It carries the token after "#", which browsers do not send to servers,
so it is in no access log. The emails leave out the user's name: anyone can sign up with someone else's address
and a "name" that is an advertisement or a bad link, and the app would deliver it.
"""
from __future__ import annotations

import hashlib
import secrets
from datetime import UTC, datetime, timedelta

from ..config import get_settings
from ..security import hash_password
from . import mail

VALID_MINUTES = 30


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


async def send_link(db, user: dict) -> None:
    token = secrets.token_urlsafe(32)
    now = datetime.now(UTC)
    await db.password_resets.insert_one({
        "_id": _digest(token), "user_id": user["_id"], "token_version": user.get("token_version", 0),
        "created_at": now, "expires_at": now + timedelta(minutes=VALID_MINUTES)})
    await mail.send(user["email"], "Reset your SpendLens password", (
        "Hello,\n\n"
        "Someone asked to reset the password of your SpendLens account. To choose a new one, open this link:\n\n"
        f"{get_settings().public_url}/reset-password#token={token}\n\n"
        f"It works once, for {VALID_MINUTES} minutes. If this wasn't you, ignore this email. Your password stays as it is.\n"))


async def use(db, token: str, new_password: str) -> dict | None:
    """Set the new password and sign out every device. Returns the user, or None for a link that does not work."""
    now = datetime.now(UTC)
    # deleting it is what makes it work only once, also for two requests at the same moment
    r = await db.password_resets.find_one_and_delete({"_id": _digest(token), "expires_at": {"$gt": now}})
    if not r:
        return None
    version = r["token_version"]
    user = await db.users.find_one_and_update(
        # users from before versions existed have no token_version and count as 0
        {"_id": r["user_id"], "token_version": {"$in": [0, None]} if version == 0 else version, "is_demo": {"$ne": True}},
        {"$set": {"password_hash": hash_password(new_password)}, "$inc": {"token_version": 1}})
    if user:
        await db.password_resets.delete_many({"user_id": user["_id"]})
    return user


async def send_notice(user: dict) -> None:
    await mail.send(user["email"], "Your SpendLens password was changed", (
        "Hello,\n\n"
        "The password of your SpendLens account was just changed with a link from a reset email, and all devices were "
        "signed out.\n\nIf this wasn't you, someone can read your email. Secure your mailbox first, then reset the "
        f"password again: {get_settings().public_url}/forgot-password\n"))
