from typing import Annotated, Optional
from uuid import UUID, uuid4

from fastapi import APIRouter, Header, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute
from pydantic import BaseModel, Field, StringConstraints

from app.api.bandkey import account, ok
from app.database import transaction


class FeedbackRoute(APIRoute):
    def get_route_handler(self):
        handle = super().get_route_handler()

        async def handle_feedback(request: Request):
            try:
                return await handle(request)
            except RequestValidationError:
                raise HTTPException(422, "反馈参数无效") from None

        return handle_feedback


router = APIRouter(prefix="/api/bandkey/feedback", tags=["feedback"], route_class=FeedbackRoute)


class FeedbackSubmission(BaseModel):
    request_id: UUID = Field(description="本次提交的 UUID，重试同一份内容时复用。")
    message: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)] = Field(
        description="反馈正文，去除首尾空白后为 1 至 2000 字。"
    )
    contact_email: Optional[Annotated[str, StringConstraints(strip_whitespace=True, max_length=254)]] = Field(
        default=None, description="选填联系邮箱。"
    )


@router.post(
    "",
    summary="提交意见反馈",
    description="支持匿名提交。使用同一请求 ID 重试相同内容时返回原反馈 ID。",
)
def submit_feedback(
    body: FeedbackSubmission,
    token: UUID = Query(..., description="登录时填写账户 UUID，匿名时填写本次请求 UUID，参与验签。"),
    authorization: Optional[str] = Header(default=None, description="选填登录会话，格式为 Bearer <session_token>。"),
):
    email = body.contact_email or None
    with transaction() as cursor:
        user_id = None
        if authorization is not None:
            user, _ = account(cursor, authorization)
            user_id = user["user_id"]
            if token.bytes != user_id:
                raise HTTPException(403, "账户标识与当前会话不一致")
        elif token != body.request_id:
            raise HTTPException(422, "匿名反馈请求标识不一致")

        cursor.execute(
            """INSERT INTO user_feedback (feedback_id, request_id, user_id, message, contact_email)
               VALUES (%s, %s, %s, %s, %s)
               ON DUPLICATE KEY UPDATE feedback_id = user_feedback.feedback_id""",
            (uuid4().bytes, body.request_id.bytes, user_id, body.message, email),
        )
        cursor.execute(
            """SELECT feedback_id, user_id, message, contact_email FROM user_feedback
               WHERE request_id = %s FOR UPDATE""",
            (body.request_id.bytes,),
        )
        saved = cursor.fetchone()
        if (saved["user_id"], saved["message"], saved["contact_email"]) != (user_id, body.message, email):
            raise HTTPException(409, "反馈请求 ID 已被使用")
        return ok({"feedback_id": str(UUID(bytes=saved["feedback_id"]))})
