-- Apply once to databases created with the original 002_bandkey.sql.
-- Add replacement unique indexes before changing the primary keys.
ALTER TABLE wrong_word_books
    ADD UNIQUE KEY uq_wrong_word_books_user (user_id);

ALTER TABLE wrong_word_books
    DROP PRIMARY KEY,
    ADD COLUMN id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY FIRST;

ALTER TABLE apple_subscriptions
    DROP PRIMARY KEY,
    ADD COLUMN id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY FIRST,
    ADD UNIQUE KEY uq_apple_subscriptions_transaction (environment, original_transaction_id);

ALTER TABLE user_recovery_keys
    ADD UNIQUE KEY uq_user_recovery_keys_user (user_id);

ALTER TABLE user_recovery_keys
    DROP PRIMARY KEY,
    ADD COLUMN id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY FIRST;
