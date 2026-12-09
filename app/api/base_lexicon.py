"""Database-backed base lexicon publication and JSON delivery."""

import json
from os import getenv
from secrets import compare_digest
from typing import Optional

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, Field

from app.api.bandkey import ok
from app.database import transaction

router = APIRouter(prefix="/api/bandkey/lexicon/base", tags=["lexicon"])


class BaseLexiconChanges(BaseModel):
    version: str = Field(max_length=64, pattern=r"^[0-9]+(?:\.[0-9]+)+$", description="新发布版本，如 3.0。")
    previous_version: Optional[str] = Field(max_length=64, description="当前版本。首次发布传 null。")
    upserts: list[str] = Field(description="新增或修改的完整 TSV 行，第一列为词条。")
    deleted_words: list[str] = Field(description="要从基础词库移除的词条。")


def latest_release(cursor):
    cursor.execute(
        "SELECT version, items FROM base_lexicon_releases ORDER BY revision DESC LIMIT 1"
    )
    return cursor.fetchone()


def version_number(version):
    return tuple(int(part) for part in version.split("."))


def word_key(row):
    return row.split("\t", 1)[0].strip()


@router.get("/content", summary="获取数据库基础词库", description="以 JSON 返回当前版本及合并后的完整词条列表。")
def get_base_content():
    with transaction() as cursor:
        release = latest_release(cursor)
    if release is None:
        raise HTTPException(503, "基础词库尚未发布")
    items = json.loads(release["items"])
    return ok({"version": release["version"], "count": len(items), "items": items})


@router.post("/releases", summary="发布数据库基础词库", description="按当前版本应用新增、更新和删除，保存完整快照。仅发布人员可调用。")
def publish_base_lexicon(
    body: BaseLexiconChanges,
    publisher_token: Optional[str] = Header(default=None, description="服务端配置的词库发布令牌。"),
):
    expected = getenv("BANDKEY_LEXICON_PUBLISHER_TOKEN", "")
    if not expected or not compare_digest((publisher_token or "").encode(), expected.encode()):
        raise HTTPException(403, "需要词库发布权限")

    updates = {word_key(row): row for row in body.upserts}
    deletes = {word.strip() for word in body.deleted_words}
    if (
        "" in updates or "" in deletes or len(updates) != len(body.upserts)
        or any("\r" in row or "\n" in row for row in body.upserts + body.deleted_words)
        or any("\t" in word for word in body.deleted_words)
    ):
        raise HTTPException(422, "词条格式无效或重复")

    with transaction() as cursor:
        cursor.execute("SELECT id FROM base_lexicon_publication_lock WHERE id = 1 FOR UPDATE")
        current = latest_release(cursor)
        previous = current["version"] if current else None
        if body.previous_version != previous or (
            previous is not None and version_number(body.version) <= version_number(previous)
        ):
            raise HTTPException(409, "基础词库版本冲突")
        items = {word_key(row): row for row in json.loads(current["items"])} if current else {}
        items.update(updates)
        for word in deletes:
            items.pop(word, None)
        payload = json.dumps(list(items.values()), ensure_ascii=False)
        if len(payload.encode("utf-8")) > 8 * 1024 * 1024:
            raise HTTPException(413, "基础词库快照超过 8 MiB")
        cursor.execute(
            "INSERT INTO base_lexicon_releases (version, items) VALUES (%s, %s)",
            (body.version, payload),
        )
    return ok({"version": body.version, "count": len(items)})
