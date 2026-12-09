from typing import Optional

import hashlib
import json
import secrets
from os import getenv
from urllib.parse import urlsplit
from uuid import UUID

from pymysql.err import IntegrityError

from fastapi import APIRouter, Header, HTTPException, Query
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
        """SELECT u.user_id, u.display_name FROM user_sessions s
           JOIN users u ON u.user_id = s.user_id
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
    user_id = str(UUID(bytes=user["user_id"]))
    return {
        "id": user_id,
        "user_id": user_id,
        "display_name": user["display_name"],
    }


class Profile(BaseModel):
    display_name: Optional[str] = Field(default=None, max_length=100, description="用户显示名称。")


def issue_session(cursor, user_id):
    token = secrets.token_urlsafe(32)
    cursor.execute(
        """INSERT INTO user_sessions (user_id, refresh_token_hash, expires_at)
           VALUES (%s, %s, UTC_TIMESTAMP(6) + INTERVAL 30 DAY)""",
        (user_id, digest(token)),
    )
    return token


@router.post(
    "/users", tags=["user"], status_code=201,
    summary="创建账户",
    description="创建 BandKey 账户，返回用户 UUID、会话令牌和首次展示的恢复密钥。",
)
def create_user(body: Profile, token: UUID = Query(..., description="由客户端生成的账户 UUID，同时参与应用验签。")):
    user_id = token.bytes
    recovery_key = secrets.token_urlsafe(32)
    with transaction() as cursor:
        try:
            cursor.execute(
                "INSERT INTO users (user_id, display_name) VALUES (%s, %s)",
                (user_id, body.display_name),
            )
        except IntegrityError as error:
            if error.args[0] != 1062:
                raise
            raise HTTPException(409, "用户 UUID 已存在") from error
        cursor.execute(
            "INSERT INTO user_recovery_keys (user_id, key_hash) VALUES (%s, %s)",
            (user_id, digest(recovery_key)),
        )
        session_token = issue_session(cursor, user_id)
    return ok({
        "id": str(token),
        "user_id": str(token),
        "display_name": body.display_name,
        "session_token": session_token,
        "recovery_key": recovery_key,
    })


class Recovery(BaseModel):
    recovery_key: str = Field(min_length=43, max_length=43, description="创建账户时获得的恢复密钥。")


@router.post(
    "/users/session", tags=["user"],
    summary="使用恢复密钥登录",
    description="恢复原账户并签发有效期为 30 天的会话令牌。",
)
def recover_session(body: Recovery):
    with transaction() as cursor:
        cursor.execute(
            """SELECT u.user_id, u.display_name FROM user_recovery_keys r
               JOIN users u ON u.user_id = r.user_id
               WHERE r.key_hash = %s AND u.deleted_at IS NULL FOR UPDATE""",
            (digest(body.recovery_key),),
        )
        user = cursor.fetchone()
        if user is None:
            raise HTTPException(401, "恢复密钥无效")
        return ok({**profile(user), "session_token": issue_session(cursor, user["user_id"])})


@router.get(
    "/users/me", tags=["user"],
    summary="查看当前账户",
    description="返回当前会话所属账户的个人资料。",
)
def get_user(authorization: Optional[str] = Header(default=None, description="登录后获得的会话令牌，请使用 Bearer <session_token> 格式。")):
    with transaction() as cursor:
        user, _ = account(cursor, authorization)
        return ok(profile(user))


@router.patch(
    "/users/me", tags=["user"],
    summary="修改昵称",
    description="更新当前账户的显示名称。",
)
def update_user(body: Profile, authorization: Optional[str] = Header(default=None, description="登录后获得的会话令牌，请使用 Bearer <session_token> 格式。")):
    with transaction() as cursor:
        user, _ = account(cursor, authorization)
        if "display_name" in body.model_fields_set:
            cursor.execute("UPDATE users SET display_name = %s WHERE user_id = %s",
                           (body.display_name, user["user_id"]))
            user["display_name"] = body.display_name
        return ok(profile(user))


@router.post(
    "/users/me/session/rotate", tags=["user"],
    summary="轮换会话令牌",
    description="签发新令牌并撤销当前令牌。",
)
def rotate_session(authorization: Optional[str] = Header(default=None, description="登录后获得的会话令牌，请使用 Bearer <session_token> 格式。")):
    token = secrets.token_urlsafe(32)
    with transaction() as cursor:
        _, token_hash = account(cursor, authorization)
        cursor.execute(
            """UPDATE user_sessions SET refresh_token_hash = %s,
               expires_at = UTC_TIMESTAMP(6) + INTERVAL 30 DAY WHERE refresh_token_hash = %s""",
            (digest(token), token_hash),
        )
    return ok({"session_token": token})


@router.delete(
    "/users/me/session", tags=["user"],
    summary="退出登录",
    description="撤销当前设备使用的会话令牌。",
)
def logout(authorization: Optional[str] = Header(default=None, description="登录后获得的会话令牌，请使用 Bearer <session_token> 格式。")):
    with transaction() as cursor:
        _, token_hash = account(cursor, authorization)
        cursor.execute("UPDATE user_sessions SET revoked_at = UTC_TIMESTAMP(6) WHERE refresh_token_hash = %s",
                       (token_hash,))
    return ok(None)


@router.delete(
    "/users/me", tags=["user"],
    summary="注销账户",
    description="软删除当前账户并撤销该账户的全部会话。",
)
def delete_user(authorization: Optional[str] = Header(default=None, description="登录后获得的会话令牌，请使用 Bearer <session_token> 格式。")):
    with transaction() as cursor:
        user, _ = account(cursor, authorization)
        cursor.execute("UPDATE users SET deleted_at = UTC_TIMESTAMP(6) WHERE user_id = %s", (user["user_id"],))
        cursor.execute("UPDATE user_sessions SET revoked_at = UTC_TIMESTAMP(6) WHERE user_id = %s AND revoked_at IS NULL",
                       (user["user_id"],))
    return ok(None)


@router.get(
    "/lexicon", tags=["lexicon"],
    summary="查询补充词库",
    description="返回当前发布的补充词库版本、HTTPS 下载地址和可选词条数。",
)
def lexicon(version: str = Query("", description="客户端当前的补充词库版本，可留空。接口返回最新发布信息，由客户端比较版本。")):
    return lexicon_release("BANDKEY_LEXICON")


@router.get(
    "/lexicon/base", tags=["lexicon"],
    summary="查询基础词库",
    description="返回公共基础词库的最新版本、HTTPS 下载地址和可选词条数。",
)
def base_lexicon():
    return lexicon_release("BANDKEY_BASE_LEXICON")


def lexicon_release(prefix):
    return ok(lexicon_metadata(prefix))


def lexicon_metadata(prefix):
    published_version = getenv(f"{prefix}_VERSION", "").strip()
    url = getenv(f"{prefix}_URL", "").strip()
    parsed = urlsplit(url)
    if not published_version or parsed.scheme != "https" or not parsed.hostname:
        raise HTTPException(503, "词库尚未发布")
    raw_count = getenv(f"{prefix}_COUNT", "").strip()
    try:
        count = int(raw_count) if raw_count else None
        if count is not None and count < 0:
            raise ValueError("negative lexicon count")
    except ValueError as error:
        raise HTTPException(503, "词库词条数量配置无效") from error
    return {"version": published_version, "url": url, "count": count}


class UserLexicon(BaseModel):
    user_id: UUID = Field(description="登录账户的 UUID，必须与会话所属账户一致。")
    revision: int = Field(ge=0, description="上次同步获得的修订号，首次上传使用 0。")
    upserts: list[str] = Field(max_length=10000, description="个人新增或修改的词条。每项是一行无表头 TSV，第一列为词条。")
    deleted_words: list[str] = Field(max_length=10000, description="个人隐藏的词条列表。应用到基础词库和个人词条后得到最终结果。")


def user_lexicon(cursor, user_id):
    cursor.execute("SELECT revision, content FROM user_lexicons WHERE user_id = %s FOR UPDATE", (user_id,))
    row = cursor.fetchone()
    content = json.loads(row["content"]) if row else {"upserts": [], "deleted_words": []}
    return {"user_id": str(UUID(bytes=user_id)), "revision": row["revision"] if row else 0, **content}


@router.get(
    "/lexicon/sync", tags=["lexicon"],
    summary="获取账户词库",
    description="返回 base 公共基础词库的发布信息，以及 personal 当前账户的增改词条、删除标记和修订号。",
)
def sync_lexicon(authorization: Optional[str] = Header(default=None, description="登录后获得的会话令牌，请使用 Bearer <session_token> 格式。")):
    with transaction() as cursor:
        user, _ = account(cursor, authorization)
        try:
            base = lexicon_metadata("BANDKEY_BASE_LEXICON")
        except HTTPException as error:
            if error.status_code != 503:
                raise
            cursor.execute(
                """SELECT version, JSON_LENGTH(items) AS count
                   FROM base_lexicon_releases ORDER BY revision DESC LIMIT 1"""
            )
            base = cursor.fetchone()
        return ok({"base": base, "personal": user_lexicon(cursor, user["user_id"])})


@router.put(
    "/lexicon/personal", tags=["lexicon"],
    summary="上传个人词库",
    description="保存个人词库的完整变更快照。修订号冲突返回 409，客户端应重新拉取后合并。",
)
def save_user_lexicon(body: UserLexicon, authorization: Optional[str] = Header(default=None, description="登录后获得的会话令牌，请使用 Bearer <session_token> 格式。")):
    with transaction() as cursor:
        user, _ = account(cursor, authorization)
        user_id = user["user_id"]
        if body.user_id.bytes != user_id:
            raise HTTPException(403, "词库用户 ID 与当前账户不一致")

        words = [line.split("\t", 1)[0].strip() for line in body.upserts]
        deleted_words = [word.strip() for word in body.deleted_words]
        if (
            any(not word for word in words + deleted_words)
            or any("\r" in line or "\n" in line for line in body.upserts + body.deleted_words)
            or any("\t" in word for word in body.deleted_words)
            or len(set(words)) != len(words)
            or len(set(deleted_words)) != len(deleted_words)
            or set(words).intersection(deleted_words)
        ):
            raise HTTPException(422, "个人词库包含无效、重复或冲突的词条")
        content = {"upserts": body.upserts, "deleted_words": deleted_words}
        payload = json.dumps(content, ensure_ascii=False)
        if len(payload.encode()) > 2 * 1024 * 1024:
            raise HTTPException(413, "个人词库超过 2 MiB")

        current = user_lexicon(cursor, user_id)
        if all(current[key] == value for key, value in content.items()):
            return ok(current)
        if body.revision != current["revision"]:
            raise HTTPException(409, "个人词库版本冲突")
        revision = current["revision"] + 1
        if current["revision"] == 0:
            cursor.execute(
                "INSERT INTO user_lexicons (user_id, revision, content) VALUES (%s, %s, %s)",
                (user_id, revision, payload),
            )
        else:
            cursor.execute(
                "UPDATE user_lexicons SET revision = %s, content = %s WHERE user_id = %s",
                (revision, payload, user_id),
            )
        return ok({"user_id": str(body.user_id), "revision": revision, **content})


class WrongWord(BaseModel):
    text: str = Field(min_length=1, max_length=255, description="错词正文。")
    hint: str = Field(max_length=2000, description="错词提示。")
    exams: list[str] = Field(default_factory=list, max_length=32, description="错词所属的考试标签列表。")
    added_at: float = Field(ge=0, allow_inf_nan=False, description="添加时间，Unix 时间戳（秒）。")
    last_typed: float = Field(ge=0, allow_inf_nan=False, description="最近一次输入的 Unix 时间戳（秒）。")
    review_count: int = Field(ge=0, description="复习次数。")


class WrongWordBook(BaseModel):
    revision: int = Field(ge=0, description="上次同步获得的修订号，首次上传使用 0。")
    items: list[WrongWord] = Field(max_length=5000, description="要保存的完整错词条目列表。")


def read_book(cursor, user_id):
    cursor.execute("SELECT revision, items FROM wrong_word_books WHERE user_id = %s", (user_id,))
    book = cursor.fetchone()
    if book is None:
        return {"revision": 0, "items": []}
    return {"revision": book["revision"], "items": json.loads(book["items"])}


@router.get(
    "/wrong-words", tags=["wrong-word"],
    summary="获取错词本",
    description="读取当前账户的错词条目和同步修订号。",
)
def get_wrong_words(authorization: Optional[str] = Header(default=None, description="登录后获得的会话令牌，请使用 Bearer <session_token> 格式。")):
    with transaction() as cursor:
        user, _ = account(cursor, authorization)
        return ok(read_book(cursor, user["user_id"]))


@router.put(
    "/wrong-words", tags=["wrong-word"],
    summary="上传错词本",
    description="保存当前账户的完整错词本。修订号冲突返回 409。",
)
def save_wrong_words(body: WrongWordBook, authorization: Optional[str] = Header(default=None, description="登录后获得的会话令牌，请使用 Bearer <session_token> 格式。")):
    if any(not word.text.strip() for word in body.items) or len({word.text for word in body.items}) != len(body.items):
        raise HTTPException(422, "错词为空或重复")
    items = [word.model_dump() for word in body.items]
    payload = json.dumps(items, ensure_ascii=False)
    if len(payload.encode()) > 2 * 1024 * 1024:
        raise HTTPException(413, "错词本超过 2 MiB")
    with transaction() as cursor:
        user, _ = account(cursor, authorization)
        current = read_book(cursor, user["user_id"])
        if items == current["items"]:
            return ok(current)
        if body.revision != current["revision"]:
            raise HTTPException(409, "错词本版本冲突")
        revision = body.revision + 1
        if current["revision"] == 0:
            cursor.execute("INSERT INTO wrong_word_books (user_id, revision, items) VALUES (%s, %s, %s)",
                           (user["user_id"], revision, payload))
        else:
            cursor.execute("UPDATE wrong_word_books SET revision = %s, items = %s WHERE user_id = %s",
                           (revision, payload, user["user_id"]))
        return ok({"revision": revision, "items": items})


class RGBA(BaseModel):
    red: float = Field(ge=0, le=1, description="红色分量，范围 0 到 1。")
    green: float = Field(ge=0, le=1, description="绿色分量，范围 0 到 1。")
    blue: float = Field(ge=0, le=1, description="蓝色分量，范围 0 到 1。")
    alpha: float = Field(ge=0, le=1, description="不透明度，范围 0 到 1。")


class ColorConfiguration(BaseModel):
    preset_id: str = Field(min_length=1, max_length=64, description="客户端颜色预设标识。")
    modules: dict[str, dict[str, RGBA]] = Field(
        max_length=64,
        description="按模块标识和颜色角色分组的 RGBA 配置。缺失角色使用默认色，空模块清除覆盖。",
    )


@router.get(
    "/users/me/color-configuration",
    tags=["user"],
    summary="获取模块颜色配置",
    description="读取当前账户已上传的颜色快照。没有上传记录时返回 null。",
)
def get_color_configuration(
    authorization: Optional[str] = Header(
        default=None, description="登录后的会话令牌，格式为 Bearer <session_token>。"
    ),
):
    with transaction() as cursor:
        user, _ = account(cursor, authorization)
        cursor.execute(
            "SELECT content FROM user_color_configurations WHERE user_id = %s",
            (user["user_id"],),
        )
        row = cursor.fetchone()
        return ok(json.loads(row["content"]) if row else None)


@router.put(
    "/users/me/color-configuration",
    tags=["user"],
    summary="上传模块颜色配置",
    description="用完整快照替换当前账户的颜色配置。账户归属由登录会话确定。",
)
def save_color_configuration(
    body: ColorConfiguration,
    authorization: Optional[str] = Header(
        default=None, description="登录后的会话令牌，格式为 Bearer <session_token>。"
    ),
):
    content = body.model_dump_json()
    if len(content.encode("utf-8")) > 64 * 1024:
        raise HTTPException(413, "颜色配置超过 64 KiB")
    with transaction() as cursor:
        user, _ = account(cursor, authorization)
        cursor.execute(
            """INSERT INTO user_color_configurations (user_id, content) VALUES (%s, %s)
               ON DUPLICATE KEY UPDATE content = %s""",
            (user["user_id"], content, content),
        )
        return ok(body.model_dump())
