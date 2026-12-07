CREATE TABLE IF NOT EXISTS user_lexicons (
    user_id BINARY(16) NOT NULL COMMENT '词库所属账户 UUID',
    revision BIGINT UNSIGNED NOT NULL COMMENT '个人词库修订号',
    content JSON NOT NULL COMMENT '个人词条和删除标记',
    PRIMARY KEY (user_id),
    CONSTRAINT fk_user_lexicons_user FOREIGN KEY (user_id)
        REFERENCES users (user_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
