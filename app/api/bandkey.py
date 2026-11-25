from typing import Optional

import hashlib
import json
import secrets
from os import getenv
from urllib.parse import urlsplit
from uuid import UUID, uuid4

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, Field

from app.database import transaction

router = APIRouter(prefix="/api/bandkey")


def ok(data):
    return {"code": 200, "data": data, "message": ""}


def digest(token: str) -> bytes:
    return hashlib.sha256(token.encode()).digest()


def account(cursor, authorization: Optional[str]):
    scheme, _, token = (authorization or "").partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise HTTPException(401, "需要用户会话")
    token_hash = digest(token)
    cursor.execute(
        """SELECT u.id, u.public_id, u.display_name FROM user_sessions s
           JOIN users u ON u.id = s.user_id
           WHERE s.refresh_token_hash = %s AND s.revoked_at IS NULL
             AND s.expires_at > UTC_TIMESTAMP(6) AND u.deleted_at IS NULL
           FOR UPDATE""",
        (token_hash,),
    )
    user = cursor.fetchone()
    if user is None:
        raise HTTPException(401, "会话无效或已过期")
    return user, token_hash


def profile(user):
    return {
        "id": str(UUID(bytes=user["public_id"])),
        "display_name": user["display_name"],
    }


class Profile(BaseModel):
    display_name: Optional[str] = Field(default=None, max_length=100)


def issue_session(cursor, user_id):
    token = secrets.token_urlsafe(32)
    cursor.execute(
        """INSERT INTO user_sessions (user_id, refresh_token_hash, expires_at)
           VALUES (%s, %s, UTC_TIMESTAMP(6) + INTERVAL 30 DAY)""",
        (user_id, digest(token)),
    )
    return token


@router.post("/users", status_code=201)
def create_user(body: Profile):
    public_id = uuid4()
    recovery_key = secrets.token_urlsafe(32)
    with transaction() as cursor:
        cursor.execute(
            "INSERT INTO users (public_id, display_name) VALUES (%s, %s)",
            (public_id.bytes, body.display_name),
        )
        user_id = cursor.lastrowid
        cursor.execute(
            "INSERT INTO user_recovery_keys (user_id, key_hash) VALUES (%s, %s)",
            (user_id, digest(recovery_key)),
        )
        token = issue_session(cursor, user_id)
    return ok({
        "id": str(public_id),
        "display_name": body.display_name,
        "session_token": token,
        "recovery_key": recovery_key,
    })


class Recovery(BaseModel):
    recovery_key: str = Field(min_length=43, max_length=43)


@router.post("/users/session")
def recover_session(body: Recovery):
    with transaction() as cursor:
        cursor.execute(
            """SELECT u.id, u.public_id, u.display_name FROM user_recovery_keys r
               JOIN users u ON u.id = r.user_id
               WHERE r.key_hash = %s AND u.deleted_at IS NULL FOR UPDATE""",
            (digest(body.recovery_key),),
        )
        user = cursor.fetchone()
        if user is None:
            raise HTTPException(401, "恢复密钥无效")
        return ok({**profile(user), "session_token": issue_session(cursor, user["id"])})


@router.get("/users/me")
def get_user(authorization: Optional[str] = Header(default=None)):
    with transaction() as cursor:
        user, _ = account(cursor, authorization)
        return ok(profile(user))


@router.patch("/users/me")
def update_user(body: Profile, authorization: Optional[str] = Header(default=None)):
    with transaction() as cursor:
        user, _ = account(cursor, authorization)
        if "display_name" in body.model_fields_set:
            cursor.execute("UPDATE users SET display_name = %s WHERE id = %s",
                           (body.display_name, user["id"]))
            user["display_name"] = body.display_name
        return ok(profile(user))


@router.post("/users/me/session/rotate")
def rotate_session(authorization: Optional[str] = Header(default=None)):
    token = secrets.token_urlsafe(32)
    with transaction() as cursor:
        _, token_hash = account(cursor, authorization)
        cursor.execute(
            """UPDATE user_sessions SET refresh_token_hash = %s,
               expires_at = UTC_TIMESTAMP(6) + INTERVAL 30 DAY WHERE refresh_token_hash = %s""",
            (digest(token), token_hash),
        )
    return ok({"session_token": token})


@router.delete("/users/me/session")
def logout(authorization: Optional[str] = Header(default=None)):
    with transaction() as cursor:
        _, token_hash = account(cursor, authorization)
        cursor.execute("UPDATE user_sessions SET revoked_at = UTC_TIMESTAMP(6) WHERE refresh_token_hash = %s",
                       (token_hash,))
    return ok(None)


@router.delete("/users/me")
def delete_user(authorization: Optional[str] = Header(default=None)):
    with transaction() as cursor:
        user, _ = account(cursor, authorization)
        cursor.execute("UPDATE users SET deleted_at = UTC_TIMESTAMP(6) WHERE id = %s", (user["id"],))
        cursor.execute("UPDATE user_sessions SET revoked_at = UTC_TIMESTAMP(6) WHERE user_id = %s AND revoked_at IS NULL",
                       (user["id"],))
    return ok(None)


@router.get("/lexicon")
def lexicon(version: str = ""):
    published_version = getenv("BANDKEY_LEXICON_VERSION", "").strip()
    url = getenv("BANDKEY_LEXICON_URL", "").strip()
    parsed = urlsplit(url)
    if not published_version or parsed.scheme != "https" or not parsed.hostname:
        raise HTTPException(503, "词库尚未发布")
    count = getenv("BANDKEY_LEXICON_COUNT")
    return ok({"version": published_version, "url": url, "count": int(count) if count else None})


class WrongWord(BaseModel):
    text: str = Field(min_length=1, max_length=255)
    hint: str = Field(max_length=2000)
    exams: list[str] = Field(default_factory=list, max_length=32)
    added_at: float = Field(ge=0, allow_inf_nan=False)
    last_typed: float = Field(ge=0, allow_inf_nan=False)
    review_count: int = Field(ge=0)


class WrongWordBook(BaseModel):
    revision: int = Field(ge=0)
    items: list[WrongWord] = Field(max_length=5000)


def read_book(cursor, user_id):
    cursor.execute("SELECT revision, items FROM wrong_word_books WHERE user_id = %s", (user_id,))
    book = cursor.fetchone()
    if book is None:
        return {"revision": 0, "items": []}
    return {"revision": book["revision"], "items": json.loads(book["items"])}


@router.get("/wrong-words")
def get_wrong_words(authorization: Optional[str] = Header(default=None)):
    with transaction() as cursor:
        user, _ = account(cursor, authorization)
        return ok(read_book(cursor, user["id"]))


@router.put("/wrong-words")
def save_wrong_words(body: WrongWordBook, authorization: Optional[str] = Header(default=None)):
    if any(not word.text.strip() for word in body.items) or len({word.text for word in body.items}) != len(body.items):
        raise HTTPException(422, "错词为空或重复")
    items = [word.model_dump() for word in body.items]
    payload = json.dumps(items, ensure_ascii=False)
    if len(payload.encode()) > 2 * 1024 * 1024:
        raise HTTPException(413, "错词本超过 2 MiB")
    with transaction() as cursor:
        user, _ = account(cursor, authorization)
        current = read_book(cursor, user["id"])
        if items == current["items"]:
            return ok(current)
        if body.revision != current["revision"]:
            raise HTTPException(409, "错词本版本冲突")
        revision = body.revision + 1
        if current["revision"] == 0:
            cursor.execute("INSERT INTO wrong_word_books (user_id, revision, items) VALUES (%s, %s, %s)",
                           (user["id"], revision, payload))
        else:
            cursor.execute("UPDATE wrong_word_books SET revision = %s, items = %s WHERE user_id = %s",
                           (revision, payload, user["id"]))
        return ok({"revision": revision, "items": items})
