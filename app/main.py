from os import getenv
from pathlib import Path
from secrets import compare_digest

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Request
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from app.api.bandkey import router as bandkey_router
from app.api.base_lexicon import router as base_lexicon_router
from app.api.feedback import router as feedback_router
from app.api.modules import router as modules_router
from app.api.openapi import describe_signature_parameters
from app.api.subscriptions import router as subscriptions_router

from app.api.client_signature_middleware import ClientSignatureMiddleware


def create_app() -> FastAPI:
    load_dotenv(Path(__file__).resolve().parents[1] / ".env", override=False, interpolate=False)
    tags = ("health", "user", "lexicon", "wrong-word", "subscription", "module", "feedback")
    app = FastAPI(
        title="BandKey DataCenter",
        openapi_tags=[{"name": name} for name in tags],
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    docs_auth = HTTPBasic(realm="BandKey Swagger")
    docs_username = getenv("BANDKEY_SWAGGER_USERNAME", "bandkey").encode()
    docs_password = getenv("BANDKEY_SWAGGER_PASSWORD", "bandkey").encode()

    def require_docs_auth(credentials: HTTPBasicCredentials = Depends(docs_auth)):
        username_matches = compare_digest(credentials.username.encode(), docs_username)
        password_matches = compare_digest(credentials.password.encode(), docs_password)
        if not (username_matches and password_matches):
            raise HTTPException(401, "Swagger 账号或密码错误", headers={
                "WWW-Authenticate": 'Basic realm="BandKey Swagger"',
            })

    @app.get("/docs", include_in_schema=False, dependencies=[Depends(require_docs_auth)])
    def swagger(request: Request):
        root_path = request.scope.get("root_path", "").rstrip("/")
        return get_swagger_ui_html(openapi_url=f"{root_path}/openapi.json", title=f"{app.title} Swagger")

    @app.get("/openapi.json", include_in_schema=False, dependencies=[Depends(require_docs_auth)])
    def openapi_schema():
        return describe_signature_parameters(app.openapi())
    app.include_router(bandkey_router)
    app.include_router(base_lexicon_router)
    app.include_router(subscriptions_router)
    app.include_router(modules_router)
    app.include_router(feedback_router)

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, error: HTTPException):
        return JSONResponse(
            status_code=error.status_code,
            content={"code": error.status_code, "data": None, "message": error.detail},
            headers=error.headers,
        )

    app.add_middleware(
        ClientSignatureMiddleware,
        app_id=getenv("BANDKEY_CLIENT_APP_ID", "").strip(),
        app_secret=getenv("BANDKEY_CLIENT_APP_SECRET", "").strip(),
    )

    @app.get(
        "/api/health", tags=["health"],
        summary="服务健康检查",
        description="检查 API 进程是否正常响应。服务端配置应用签名密钥时，请求须带验签参数。",
    )
    async def health() -> dict:
        return {"code": 200, "data": {"status": "ok"}, "message": ""}

    return app


app = create_app()
