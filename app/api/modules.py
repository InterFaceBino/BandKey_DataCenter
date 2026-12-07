from os import getenv
from time import time
from typing import Literal, Optional
from uuid import UUID

from fastapi import APIRouter, Header, Query, HTTPException

from app.api.bandkey import account, ok
from app.database import transaction

router = APIRouter(prefix="/api/bandkey/modules", tags=["module"])


def product_type(cursor, product_id):
    cursor.execute(
        """SELECT m.purchase_type FROM module_skus p
           JOIN module_catalog m ON m.module_code = p.module_code
           WHERE p.sku_code = %s""",
        (product_id,),
    )
    product = cursor.fetchone()
    return product["purchase_type"] if product else None


def save_unlock(cursor, user_id, purchase):
    if not purchase.appAccountToken or purchase.appAccountToken.lower() != str(UUID(bytes=user_id)):
        raise HTTPException(403, "Apple 交易不属于当前账户")
    if getattr(purchase.type, "value", purchase.type) != "Non-Consumable" or not all((
        purchase.environment, purchase.originalTransactionId,
        purchase.productId, purchase.purchaseDate, purchase.signedDate,
    )):
        raise HTTPException(422, "Apple 一次性解锁交易字段无效")

    key = (purchase.environment.value, purchase.originalTransactionId)
    cursor.execute(
        """INSERT INTO user_module_unlocks
           (environment, original_transaction_id, product_id, user_id,
            purchased_at_ms, revoked_at_ms, signed_at_ms)
           VALUES (%s, %s, %s, %s, %s, %s, %s)
           ON DUPLICATE KEY UPDATE original_transaction_id = VALUES(original_transaction_id)""",
        (*key, purchase.productId, user_id, purchase.purchaseDate,
         purchase.revocationDate, purchase.signedDate),
    )
    cursor.execute(
        """SELECT user_id, product_id, signed_at_ms, revoked_at_ms FROM user_module_unlocks
           WHERE environment = %s AND original_transaction_id = %s FOR UPDATE""",
        key,
    )
    existing = cursor.fetchone()
    if existing["user_id"] != user_id or existing["product_id"] != purchase.productId:
        raise HTTPException(409, "交易已绑定其他账户或商品")
    if purchase.signedDate >= existing["signed_at_ms"]:
        cursor.execute(
            """UPDATE user_module_unlocks SET revoked_at_ms = %s, signed_at_ms = %s
               WHERE environment = %s AND original_transaction_id = %s""",
            (purchase.revocationDate, purchase.signedDate, *key),
        )
        return purchase.revocationDate is None
    return existing["revoked_at_ms"] is None


@router.get(
    "",
    summary="查询功能模块",
    description="返回模块目录、平台购买能力以及当前账户的模块解锁状态。",
)
def get_modules(
    authorization: Optional[str] = Header(default=None, description="登录后获得的会话令牌，请使用 Bearer <session_token> 格式。"),
    platform: Optional[Literal["ios", "android"]] = Query(None, description="客户端平台，取值为 ios 或 android。传入时参与应用验签，省略时使用兼容响应格式。"),
):
    with transaction() as cursor:
        user, _ = account(cursor, authorization)
        environment = getenv("BANDKEY_APPLE_ENVIRONMENT", "Production")
        cursor.execute(
            """SELECT m.module_code, m.display_name, m.purchase_type,
                      m.default_price_cny_fen, p.sku_code,
                      CASE m.purchase_type
                          WHEN 'non_consumable' THEN EXISTS (
                              SELECT 1 FROM user_module_unlocks u
                              JOIN module_skus purchased ON purchased.sku_code = u.product_id
                              LEFT JOIN module_bundle_members member
                                ON member.bundle_code = purchased.module_code AND member.module_code = m.module_code
                              WHERE u.user_id = %s AND u.environment = %s AND u.revoked_at_ms IS NULL
                                AND (purchased.module_code = m.module_code OR member.module_code IS NOT NULL)
                          )
                          WHEN 'subscription' THEN EXISTS (
                              SELECT 1 FROM apple_subscriptions s
                              WHERE s.user_id = %s AND s.environment = %s AND s.product_id = p.sku_code
                                AND s.revoked_at_ms IS NULL AND s.expires_at_ms > %s
                          )
                      END AS unlocked
               FROM module_catalog m
               LEFT JOIN module_skus p ON p.module_code = m.module_code
               ORDER BY m.module_code, p.sku_code""",
            (user["user_id"], environment, user["user_id"], environment, int(time() * 1000)),
        )
        modules = {}
        for row in cursor.fetchall():
            sku_code = row.pop("sku_code")
            unlocked = bool(row.pop("unlocked"))
            module = modules.setdefault(
                row["module_code"],
                {**row, "module_key": row["module_code"], "sku_codes": [], "unlocked": False},
            )
            if sku_code and platform != "android":
                module["sku_codes"].append(sku_code)
            module["unlocked"] |= unlocked
        cursor.execute("SELECT module_code FROM module_bundle_members WHERE bundle_code = 'full_bundle'")
        members = cursor.fetchall()
        if members and all(modules[member["module_code"]]["unlocked"] for member in members):
            modules["full_bundle"]["unlocked"] = True
        for module in modules.values():
            module["product_ids"] = module["sku_codes"]
            if platform is not None:
                module["purchase_available"] = bool(module["sku_codes"])
        return ok(list(modules.values()))
