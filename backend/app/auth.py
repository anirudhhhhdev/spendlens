from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, EmailStr, Field, field_validator
from pymongo.errors import DuplicateKeyError

from . import ratelimit
from .db import get_db
from .ratelimit import client_ip
from .security import check_new_password, create_token, current_user, hash_password, verify_password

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
    return {"id": str(u["_id"]), "name": u["name"], "email": u["email"], "is_demo": bool(u.get("is_demo"))}


@router.post("/register", status_code=201)
async def register(body: RegisterIn, request: Request):
    ratelimit.enforce(ratelimit.register_per_ip, client_ip(request),
                      "Too many new accounts from this network. Try again in an hour.")
    doc = {
        "name": body.name.strip(),
        "email": body.email.lower(),
        "password_hash": hash_password(body.password),
        "created_at": datetime.now(timezone.utc),
    }
    try:
        res = await get_db().users.insert_one(doc)
    except DuplicateKeyError:
        raise HTTPException(409, "An account with this email already exists")
    doc["_id"] = res.inserted_id
    return {"token": create_token(str(res.inserted_id)), "user": public_user(doc)}


@router.post("/login")
async def login(body: LoginIn, request: Request):
    email = body.email.lower()
    pair = (email, client_ip(request))
    # 1) this address has failed too often for this email: block the address, not the account (A6)
    retry = ratelimit.login_failures.retry_after(pair)
    if retry:
        raise ratelimit.too_many(retry, f"Too many failed sign-ins from this network. Try again in {ratelimit.wait_text(retry)}.")
    # 2) this email has failed from many addresses: a short, growing delay, capped (A6)
    retry = ratelimit.login_backoff.retry_after(email)
    if retry:
        raise ratelimit.too_many(retry, f"Several wrong passwords for this account. Wait {ratelimit.wait_text(retry)} and try again.")
    u = await get_db().users.find_one({"email": email})
    if not u or not verify_password(body.password, u["password_hash"]):
        ratelimit.login_failures.hit(pair)
        ratelimit.login_backoff.hit(email)
        raise HTTPException(401, "Incorrect email or password")
    ratelimit.login_failures.reset(pair)
    ratelimit.login_backoff.reset(email)
    return {"token": create_token(str(u["_id"])), "user": public_user(u)}


@router.get("/me")
async def me(user: dict = Depends(current_user)):
    return public_user(user)
