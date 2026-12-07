-- MySQL 5.7.40+; application connections should use UTC.
CREATE TABLE users (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT '内部自增主键',
    user_id BINARY(16) NOT NULL COMMENT '用户 UUID（二进制 16 字节）',
    display_name VARCHAR(100) NULL COMMENT '用户显示名称',
    created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) COMMENT '创建时间（UTC）',
    updated_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6)
        ON UPDATE CURRENT_TIMESTAMP(6) COMMENT '更新时间（UTC）',
    deleted_at DATETIME(6) NULL COMMENT '软删除时间（UTC），空值表示未删除',
    PRIMARY KEY (id),
    UNIQUE KEY uq_users_user_id (user_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE user_identities (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT '内部自增主键',
    user_id BINARY(16) NOT NULL COMMENT '关联用户的 UUID（二进制 16 字节）',
    issuer VARBINARY(255) NOT NULL COMMENT '身份提供方签发者标识',
    subject VARBINARY(255) NOT NULL COMMENT '用户在身份提供方的唯一标识',
    created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) COMMENT '创建时间（UTC）',
    PRIMARY KEY (id),
    UNIQUE KEY uq_user_identities_issuer_subject (issuer, subject),
    KEY ix_user_identities_user (user_id),
    CONSTRAINT fk_user_identities_user FOREIGN KEY (user_id)
        REFERENCES users (user_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE user_sessions (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT '内部自增主键',
    user_id BINARY(16) NOT NULL COMMENT '关联用户的 UUID（二进制 16 字节）',
    refresh_token_hash BINARY(32) NOT NULL COMMENT '刷新令牌哈希值',
    created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) COMMENT '创建时间（UTC）',
    expires_at DATETIME(6) NOT NULL COMMENT '会话到期时间（UTC）',
    revoked_at DATETIME(6) NULL COMMENT '会话撤销时间（UTC），空值表示未撤销',
    PRIMARY KEY (id),
    UNIQUE KEY uq_user_sessions_refresh_token_hash (refresh_token_hash),
    KEY ix_user_sessions_user (user_id),
    KEY ix_user_sessions_expires_at (expires_at),
    CONSTRAINT fk_user_sessions_user FOREIGN KEY (user_id)
        REFERENCES users (user_id) ON DELETE CASCADE
    /*!80016 , CONSTRAINT chk_user_sessions_expiration CHECK (expires_at > created_at) */
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
