import json
from datetime import UTC, datetime
from typing import Literal

from bson import ObjectId
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from fastapi.encoders import jsonable_encoder
from fastapi.responses import Response
from pydantic import BaseModel, EmailStr, Field, field_validator
from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

from . import ratelimit
from .db import get_db
from .ratelimit import client_ip
from .security import check_new_password, create_token, current_user, hash_password, verify_password
from .services import account, demo, mail, password_reset

router = APIRouter(prefix="/api/auth", tags=["auth"])


class RegisterIn(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    email: EmailStr
    password: str

    _pw = field_validator("password")(lambda v: check_new_password(v))


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(max_length=1024)  # wrong-but-long passwords just fail; this only bounds the body


def public_user(u: dict) -> dict:
    return {"id": str(u["_id"]), "name": u["name"], "email": u["email"], "is_demo": bool(u.get("is_demo")),
            "keep_photos": u.get("keep_photos", True)}


@router.post("/register", status_code=201)
async def register(body: RegisterIn, request: Request):
    ratelimit.enforce(ratelimit.register_per_ip, client_ip(request),
                      "Too many new accounts from this network. Try again in an hour.")
    doc = {
        "name": body.name.strip(),
        "email": body.email.lower(),
        "password_hash": hash_password(body.password),
        "token_version": 0,
        "created_at": datetime.now(UTC),
    }
    try:
        res = await get_db().users.insert_one(doc)
    except DuplicateKeyError:
        raise HTTPException(409, "An account with this email already exists")
    doc["_id"] = res.inserted_id
    return {"token": create_token(doc), "user": public_user(doc)}


@router.post("/login")
async def login(body: LoginIn, request: Request, background: BackgroundTasks):
    email = body.email.lower()
    pair = (email, client_ip(request))
    # 1) this address has failed too often for this email: block the address, not the account (A6)
    retry = ratelimit.login_failures.retry_after(pair)
    if retry:
        raise ratelimit.too_many(retry, f"Too many failed sign-ins from this network. Try again in {ratelimit.wait_text(retry)}.")
    # 2) this email has failed from many addresses: a short, growing delay, capped (A6)
    retry = ratelimit.login_backoff.retry_after(email)
    if retry:
        raise ratelimit.too_many(
            retry, f"Several wrong passwords for this account. Wait {ratelimit.wait_text(retry)} and try again.")
    u = await get_db().users.find_one({"email": email})
    if not u or not verify_password(body.password, u["password_hash"]):
        ratelimit.login_failures.hit(pair)
        ratelimit.login_backoff.hit(email)
        raise HTTPException(401, "Incorrect email or password")
    ratelimit.login_failures.reset(pair)
    ratelimit.login_backoff.reset(email)
    if u.get("is_demo"):
        u = await demo.enter(background)
    return {"token": create_token(u), "user": public_user(u)}


@router.post("/demo")
async def demo_login(request: Request, background: BackgroundTasks):
    """"Try the demo": signs in to the shared demo account without typing anything (A4)."""
    ratelimit.enforce(ratelimit.demo_logins_per_ip, client_ip(request), "Too many demo sign-ins. Try again in a while.")
    u = await demo.enter(background)
    return {"token": create_token(u), "user": public_user(u)}


# ---------- forgotten password ----------

class ForgotIn(BaseModel):
    email: EmailStr


class ResetIn(BaseModel):
    token: str = Field(min_length=20, max_length=200)
    new_password: str

    _pw = field_validator("new_password")(lambda v: check_new_password(v))


@router.get("/options")
async def options():
    """What the sign-in page can offer."""
    return {"password_reset": mail.configured()}


@router.post("/forgot-password")
async def forgot_password(body: ForgotIn, request: Request, background: BackgroundTasks):
    """Emails a reset link. The answer is the same whether or not the account exists, so nobody can use it to
    find out who has one; the link is made and sent after the response, so the time it takes tells nothing either."""
    if not mail.configured():
        raise HTTPException(503, "Password reset by email is not set up yet.")
    email = body.email.lower()
    ratelimit.enforce(ratelimit.reset_per_ip, client_ip(request), "Too many reset requests. Try again in an hour.")
    ratelimit.enforce(ratelimit.reset_per_email, email,
                      "Several links were already requested for this email. Check the spam folder, or try again in an hour.")
    u = await get_db().users.find_one({"email": email})
    if u and not u.get("is_demo") and not ratelimit.reset_emails.retry_after("all"):
        ratelimit.reset_emails.hit("all")
        background.add_task(password_reset.send_link, get_db(), u)
    return {"ok": True, "valid_minutes": password_reset.VALID_MINUTES}


@router.post("/reset-password")
async def reset_password(body: ResetIn, request: Request, background: BackgroundTasks):
    """Signs out every device. The user then signs in with the new password."""
    ratelimit.enforce(ratelimit.reset_per_ip, client_ip(request), "Too many reset requests. Try again in an hour.")
    u = await password_reset.use(get_db(), body.token, body.new_password)
    if not u:
        raise HTTPException(400, "This link has expired or was already used. Ask for a new one.")
    ratelimit.login_backoff.reset(u["email"])  # wrong guesses before the reset must not delay the new password
    background.add_task(password_reset.send_notice, u)
    return {"ok": True}


@router.get("/me")
async def me(user: dict = Depends(current_user)):
    return public_user(user)


# ---------- account basics (A10) ----------

def _not_demo(user: dict, what: str) -> None:
    if user.get("is_demo"):
        raise HTTPException(403, f"The demo account is shared, so you can't {what}. Sign up for your own account.")


class SettingsIn(BaseModel):
    keep_photos: bool


@router.patch("/me")
async def update_settings(body: SettingsIn, user: dict = Depends(current_user)):
    """`keep_photos` false: the receipt photo is deleted as soon as its expense is saved (B4)."""
    _not_demo(user, "change its settings")
    u = await get_db().users.find_one_and_update({"_id": user["_id"]}, {"$set": {"keep_photos": body.keep_photos}},
                                                 return_document=ReturnDocument.AFTER)
    return public_user(u)


class ChangePasswordIn(BaseModel):
    current_password: str = Field(max_length=1024)
    new_password: str

    _pw = field_validator("new_password")(lambda v: check_new_password(v))


@router.post("/change-password")
async def change_password(body: ChangePasswordIn, user: dict = Depends(current_user)):
    """Signs out every other device; the caller gets a fresh token."""
    _not_demo(user, "change its password")
    if not verify_password(body.current_password, user["password_hash"]):
        raise HTTPException(403, "Your current password is not right")
    u = await get_db().users.find_one_and_update(
        {"_id": user["_id"]},
        {"$set": {"password_hash": hash_password(body.new_password)}, "$inc": {"token_version": 1}},
        return_document=ReturnDocument.AFTER)
    return {"token": create_token(u), "user": public_user(u)}


@router.post("/logout-all")
async def logout_all(user: dict = Depends(current_user)):
    """Every token issued so far stops working, including the one used for this call."""
    _not_demo(user, "sign it out everywhere")
    await get_db().users.update_one({"_id": user["_id"]}, {"$inc": {"token_version": 1}})
    return {"ok": True}


class DeleteAccountIn(BaseModel):
    password: str = Field(max_length=1024)
    confirm: Literal["DELETE"]  # typed by the user in the dialog


@router.delete("/me")
async def delete_me(body: DeleteAccountIn, user: dict = Depends(current_user)):
    """Delete the account and everything in it. Cannot be undone."""
    _not_demo(user, "delete it")
    if not verify_password(body.password, user["password_hash"]):
        raise HTTPException(403, "Your password is not right")
    db = get_db()
    # end every session first, so no other device writes while the data is being removed
    await db.users.update_one({"_id": user["_id"]}, {"$inc": {"token_version": 1}})
    removed = await account.delete_user_data(db, user["_id"])
    await db.users.delete_one({"_id": user["_id"]})
    return {"deleted": True, "removed": removed}


@router.get("/export")
async def export_all(user: dict = Depends(current_user)):
    data = await account.export_user_data(get_db(), user)
    body = json.dumps(jsonable_encoder(data, custom_encoder={ObjectId: str}), ensure_ascii=False, indent=1)
    return Response(body, media_type="application/json",
                    headers={"Content-Disposition": 'attachment; filename="spendlens-export.json"'})
