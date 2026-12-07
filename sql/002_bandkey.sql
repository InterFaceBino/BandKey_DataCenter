CREATE TABLE wrong_word_books (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT '内部自增主键',
    user_id BINARY(16) NOT NULL COMMENT '关联用户的 UUID（二进制 16 字节）',
    revision BIGINT UNSIGNED NOT NULL DEFAULT 0 COMMENT '错词本同步版本号，初始为 0',
    items JSON NOT NULL COMMENT '错词条目列表（JSON）',
    PRIMARY KEY (id),
    UNIQUE KEY uq_wrong_word_books_user (user_id),
    CONSTRAINT fk_wrong_word_books_user FOREIGN KEY (user_id)
        REFERENCES users (user_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE apple_subscriptions (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT '内部自增主键',
    environment VARCHAR(16) CHARACTER SET ascii COLLATE ascii_bin NOT NULL COMMENT 'Apple 交易环境',
    original_transaction_id VARCHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL COMMENT 'Apple 原始交易 ID',
    user_id BINARY(16) NOT NULL COMMENT '关联用户的 UUID（二进制 16 字节）',
    transaction_id VARCHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL COMMENT 'Apple 本次交易 ID',
    product_id VARCHAR(255) NOT NULL COMMENT 'Apple 内购产品 ID',
    expires_at_ms BIGINT UNSIGNED NOT NULL COMMENT '订阅到期时间（Unix 毫秒）',
    revoked_at_ms BIGINT UNSIGNED NULL COMMENT '交易撤销时间（Unix 毫秒），空值表示未撤销',
    purchased_at_ms BIGINT UNSIGNED NOT NULL COMMENT '交易购买时间（Unix 毫秒）',
    signed_at_ms BIGINT UNSIGNED NOT NULL COMMENT 'Apple 交易数据签名时间（Unix 毫秒）',
    PRIMARY KEY (id),
    UNIQUE KEY uq_apple_subscriptions_transaction (environment, original_transaction_id),
    KEY ix_apple_subscriptions_user (user_id),
    CONSTRAINT fk_apple_subscriptions_user FOREIGN KEY (user_id)
        REFERENCES users (user_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE user_recovery_keys (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT '内部自增主键',
    user_id BINARY(16) NOT NULL COMMENT '关联用户的 UUID（二进制 16 字节）',
    key_hash BINARY(32) NOT NULL COMMENT '账户恢复密钥的哈希值',
    PRIMARY KEY (id),
    UNIQUE KEY uq_user_recovery_keys_user (user_id),
    UNIQUE KEY uq_user_recovery_key_hash (key_hash),
    CONSTRAINT fk_recovery_key_user FOREIGN KEY (user_id)
        REFERENCES users (user_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
