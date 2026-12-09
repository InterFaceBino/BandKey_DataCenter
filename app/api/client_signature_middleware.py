import hashlib
import secrets

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.types import ASGIApp

from app.api.client_signature import (
    content_type_base,
    flatten_query_params_for_sign,
    merge_query_and_urlencoded_form,
    parse_urlencoded_flat,
    verify_client_sign,
)


def forbidden(message: str) -> JSONResponse:
    return JSONResponse(
        status_code=403, content={"code": 403, "data": None, "message": message}
    )


class ClientSignatureMiddleware(BaseHTTPMiddleware):
    def __init__(self, app: ASGIApp, *, app_id: str, app_secret: str) -> None:
        super().__init__(app)
        self.app_id = app_id
        self.app_secret = app_secret

    async def dispatch(
        self, request: Request, call_next: RequestResponseEndpoint
    ) -> Response:
        path = request.url.path
        if path != "/api" and not path.startswith("/api/"):
            return await call_next(request)

        if path == "/api/bandkey/subscriptions/apple/notifications" and request.method == "POST":
            return await call_next(request)

        if not self.app_secret:
            if path == "/api/health":
                return await call_next(request)
            return JSONResponse(
                status_code=503,
                content={"code": 503, "data": None, "message": "客户端验签未配置"},
            )
            return await call_next(request)

        params = dict(request.query_params)
        query_platform = params.get("platform")
        if content_type_base(request.headers.get("content-type")) == (
            "application/x-www-form-urlencoded"
        ):
            try:
                form = parse_urlencoded_flat(await request.body())
            except UnicodeDecodeError:
                return forbidden("签名参数编码无效")
            params = merge_query_and_urlencoded_form(params, form)

        platform = params.get("platform")
        if platform is not None and (
            platform not in {"ios", "android"}
            or (query_platform is not None and query_platform != platform)
        ):
            return forbidden("platform 必须为 ios 或 android，且查询参数与表单中的值须一致")

        legacy_lexicon = path in {"/api/bandkey/lexicon", "/api/bandkey/lexicon/base/content"} and request.method == "GET"
        if not params.get("nonce", "").strip() or (
            not legacy_lexicon and not params.get("token", "").strip()
        ):
            return forbidden("缺少必填公共参数 token 或 nonce")

        sign = params.get("sign", "").strip()
        if not sign:
            return forbidden("缺少签名字段 sign")

        if self.app_id and params.get("app_id", "").strip() != self.app_id:
            return forbidden("app_id 无效")

        if not sign.isascii() or not verify_client_sign(
            signing_params=flatten_query_params_for_sign(params),
            sign=sign,
            app_secret=self.app_secret,
        ):
            return forbidden("签名无效")

        if path.startswith("/api/bandkey/") and request.method in {"POST", "PUT", "PATCH", "DELETE"}:
            body = await request.body()
            if body:
                supplied_digest = params.get("body_sha256", "")
                actual_digest = hashlib.sha256(body).hexdigest()
                if not supplied_digest.isascii() or not secrets.compare_digest(actual_digest, supplied_digest):
                    return forbidden("请求体摘要无效")

        return await call_next(request)
