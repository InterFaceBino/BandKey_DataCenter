CREATE TABLE IF NOT EXISTS user_color_configurations (
    user_id BINARY(16) NOT NULL COMMENT '配置所属账户 UUID',
    content JSON NOT NULL COMMENT '预设和各模块颜色的完整快照',
    PRIMARY KEY (user_id),
    CONSTRAINT fk_user_color_configurations_user FOREIGN KEY (user_id)
        REFERENCES users (user_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
