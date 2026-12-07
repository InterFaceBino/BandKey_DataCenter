from typing import Optional

from functools import lru_cache
from os import getenv
from pathlib import Path
from time import time
from uuid import UUID

from appstoreserverlibrary.models.Environment import Environment
from appstoreserverlibrary.signed_data_verifier import SignedDataVerifier, VerificationException
from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, Field

from app.api.bandkey import account, ok
from app.api.modules import product_type, save_unlock
from app.database import transaction

router = APIRouter(prefix="/api/bandkey/subscriptions", tags=["subscription"])


@lru_cache
def build_verifier(bundle_id, environment, app_id, certificate_paths):
    certs = [Path(path).read_bytes() for path in certificate_paths]
    return SignedDataVerifier(certs, True, environment, bundle_id, app_id)


def verifier():
    bundle_id = getenv("BANDKEY_APPLE_BUNDLE_ID")
    name = getenv("BANDKEY_APPLE_ENVIRONMENT", "Production")
    raw_app_id = getenv("BANDKEY_APPLE_APP_ID")
    paths = tuple(path.strip() for path in getenv("BANDKEY_APPLE_ROOT_CERTS", "").split(",") if path.strip())
    if not bundle_id or not paths or (name == "Production" and not raw_app_id):
        raise HTTPException(503, "Apple 交易验签未配置")
    try:
        environment = {"Production": Environment.PRODUCTION, "Sandbox": Environment.SANDBOX}[name]
        return build_verifier(bundle_id, environment, int(raw_app_id) if raw_app_id else None, paths)
    except (KeyError, ValueError, OSError) as error:
        raise HTTPException(503, "Apple 交易验签配置无效") from error


class SignedTransaction(BaseModel):
    signed_transaction_info: str = Field(min_length=1, max_length=32000, description="StoreKit 返回的 Apple 签名交易 JWS。")


class SignedNotification(BaseModel):
    signedPayload: str = Field(min_length=1, max_length=128000, description="Apple 服务器通知 V2 的签名载荷 JWS。")


def decode_transaction(checker, signed):
    try:
        return checker.verify_and_decode_signed_transaction(signed)
    except VerificationException as error:
        raise HTTPException(400, "Apple 交易签名无效") from error


def save_subscription(cursor, user, purchase):
    products = {product.strip() for product in getenv("BANDKEY_APPLE_SUBSCRIPTION_PRODUCTS", "").split(",") if product.strip()}
    if not products:
        raise HTTPException(503, "订阅商品未配置")
    if not purchase.appAccountToken or purchase.appAccountToken.casefold() != str(UUID(bytes=user["user_id"])):
        raise HTTPException(403, "Apple 交易不属于当前账户")
    if purchase.productId not in products or purchase.expiresDate is None:
        raise HTTPException(422, "交易不对应 BandKey 订阅商品")
    if not all((purchase.environment, purchase.originalTransactionId, purchase.transactionId, purchase.purchaseDate, purchase.signedDate)):
        raise HTTPException(422, "Apple 订阅交易字段不完整")

    key = (purchase.environment.value, purchase.originalTransactionId)
    values = (purchase.transactionId, purchase.productId, purchase.expiresDate,
              purchase.revocationDate, purchase.purchaseDate, purchase.signedDate)
    cursor.execute(
        """SELECT user_id, signed_at_ms, purchased_at_ms FROM apple_subscriptions
           WHERE environment = %s AND original_transaction_id = %s FOR UPDATE""", key,
    )
    current = cursor.fetchone()
    if current is None:
        cursor.execute(
            """INSERT INTO apple_subscriptions
               (environment, original_transaction_id, user_id, transaction_id, product_id,
                expires_at_ms, revoked_at_ms, purchased_at_ms, signed_at_ms)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)""", (*key, user["user_id"], *values),
        )
    elif current["user_id"] != user["user_id"]:
        raise HTTPException(409, "订阅已绑定其他账户")
    elif (purchase.purchaseDate, purchase.signedDate) >= (current["purchased_at_ms"], current["signed_at_ms"]):
        cursor.execute(
            """UPDATE apple_subscriptions SET transaction_id = %s, product_id = %s,
               expires_at_ms = %s, revoked_at_ms = %s, purchased_at_ms = %s, signed_at_ms = %s
               WHERE environment = %s AND original_transaction_id = %s""", (*values, *key),
        )


def subscription_status(cursor, user_id):
    cursor.execute(
        """SELECT environment, original_transaction_id, transaction_id, product_id,
                  expires_at_ms, revoked_at_ms
           FROM apple_subscriptions WHERE user_id = %s ORDER BY expires_at_ms DESC""",
        (user_id,),
    )
    now = int(time() * 1000)
    items = cursor.fetchall()
    for item in items:
        item["active"] = item["revoked_at_ms"] is None and item["expires_at_ms"] > now
    return ok({"active": any(item["active"] for item in items), "items": items})


@router.get(
    "",
    summary="查询订阅权益",
    description="返回当前账户的订阅记录和有效状态。",
)
def get_subscriptions(authorization: Optional[str] = Header(default=None, description="登录后获得的会话令牌，请使用 Bearer <session_token> 格式。")):
    with transaction() as cursor:
        user, _ = account(cursor, authorization)
        return subscription_status(cursor, user["user_id"])


@router.post(
    "/apple/verify",
    summary="校验 Apple 订阅交易",
    description="验证 Apple 签名并更新当前账户的订阅权益。",
)
def verify_subscription(body: SignedTransaction, authorization: Optional[str] = Header(default=None, description="登录后获得的会话令牌，请使用 Bearer <session_token> 格式。")):
    purchase = decode_transaction(verifier(), body.signed_transaction_info)
    with transaction() as cursor:
        user, _ = account(cursor, authorization)
        save_subscription(cursor, user, purchase)
        return subscription_status(cursor, user["user_id"])


@router.post(
    "/apple/unlocks/verify",
    summary="校验 Apple 买断交易",
    description="验证 Apple 签名并记录当前账户的模块买断权益。",
)
def verify_module_unlock(body: SignedTransaction, authorization: Optional[str] = Header(default=None, description="登录后获得的会话令牌，请使用 Bearer <session_token> 格式。")):
    purchase = decode_transaction(verifier(), body.signed_transaction_info)
    with transaction() as cursor:
        user, _ = account(cursor, authorization)
        if product_type(cursor, purchase.productId) != "non_consumable":
            raise HTTPException(422, "交易不对应一次性解锁商品")
        unlocked = save_unlock(cursor, user["user_id"], purchase)
        return ok({"product_id": purchase.productId, "unlocked": unlocked})


@router.post(
    "/apple/notifications",
    summary="接收 Apple 服务器通知",
    description="供 Apple Server Notifications V2 调用。服务端校验 Apple 签名后处理交易状态。",
)
def apple_notification(body: SignedNotification):
    checker = verifier()
    try:
        event = checker.verify_and_decode_notification(body.signedPayload)
    except VerificationException as error:
        raise HTTPException(400, "Apple 通知签名无效") from error
    if not event.data or not event.data.signedTransactionInfo:
        return ok(None)
    purchase = decode_transaction(checker, event.data.signedTransactionInfo)
    if not purchase.appAccountToken:
        return ok(None)
    with transaction() as cursor:
        purchase_type = product_type(cursor, purchase.productId)
        products = {product.strip() for product in getenv("BANDKEY_APPLE_SUBSCRIPTION_PRODUCTS", "").split(",") if product.strip()}
        is_subscription = purchase.productId in products and purchase.expiresDate is not None
        if purchase_type != "non_consumable" and not is_subscription:
            return ok(None)
        cursor.execute("SELECT user_id FROM users WHERE user_id = %s AND deleted_at IS NULL FOR UPDATE",
                       (UUID(purchase.appAccountToken).bytes,))
        user = cursor.fetchone()
        if user and purchase_type == "non_consumable":
            save_unlock(cursor, user["user_id"], purchase)
        elif user:
            save_subscription(cursor, user, purchase)
    return ok(None)
