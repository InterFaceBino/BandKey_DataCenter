CREATE TABLE wrong_word_books (
    user_id BIGINT UNSIGNED NOT NULL,
    revision BIGINT UNSIGNED NOT NULL DEFAULT 0,
    items JSON NOT NULL,
    PRIMARY KEY (user_id),
    CONSTRAINT fk_wrong_word_books_user FOREIGN KEY (user_id)
        REFERENCES users (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE apple_subscriptions (
    environment VARCHAR(16) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    original_transaction_id VARCHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    user_id BIGINT UNSIGNED NOT NULL,
    transaction_id VARCHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    product_id VARCHAR(255) NOT NULL,
    expires_at_ms BIGINT UNSIGNED NOT NULL,
    revoked_at_ms BIGINT UNSIGNED NULL,
    purchased_at_ms BIGINT UNSIGNED NOT NULL,
    signed_at_ms BIGINT UNSIGNED NOT NULL,
    PRIMARY KEY (environment, original_transaction_id),
    KEY ix_apple_subscriptions_user (user_id),
    CONSTRAINT fk_apple_subscriptions_user FOREIGN KEY (user_id)
        REFERENCES users (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE user_recovery_keys (
    user_id BIGINT UNSIGNED NOT NULL,
    key_hash BINARY(32) NOT NULL,
    PRIMARY KEY (user_id),
    UNIQUE KEY uq_user_recovery_key_hash (key_hash),
    CONSTRAINT fk_recovery_key_user FOREIGN KEY (user_id)
        REFERENCES users (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
