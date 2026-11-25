from os import getenv

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from app.api.bandkey import router as bandkey_router
from app.api.subscriptions import router as subscriptions_router

from app.api.client_signature_middleware import ClientSignatureMiddleware


def create_app() -> FastAPI:
    app = FastAPI(title="BandKey DataCenter")
    app.include_router(bandkey_router)
    app.include_router(subscriptions_router)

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

    @app.get("/api/health")
    async def health() -> dict:
        return {"code": 200, "data": {"status": "ok"}, "message": ""}

    return app


app = create_app()
