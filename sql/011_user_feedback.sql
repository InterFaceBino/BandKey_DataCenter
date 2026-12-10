CREATE TABLE IF NOT EXISTS user_feedback (
    feedback_id BINARY(16) NOT NULL COMMENT '反馈 UUID',
    request_id BINARY(16) NOT NULL COMMENT '客户端幂等请求 UUID',
    user_id BINARY(16) NULL COMMENT '登录用户 UUID，匿名反馈为空',
    message VARCHAR(2000) NOT NULL COMMENT '反馈正文',
    contact_email VARCHAR(254) NULL COMMENT '选填联系邮箱',
    created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    PRIMARY KEY (feedback_id),
    UNIQUE KEY uq_user_feedback_request (request_id),
    KEY ix_user_feedback_user (user_id),
    CONSTRAINT fk_user_feedback_user FOREIGN KEY (user_id)
        REFERENCES users (user_id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
