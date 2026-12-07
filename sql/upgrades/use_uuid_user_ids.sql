-- Run after add_bandkey_ids.sql on the original schema, with the application stopped.
ALTER TABLE users CHANGE COLUMN public_id user_id BINARY(16) NOT NULL,
    RENAME INDEX uq_users_public_id TO uq_users_user_id;

ALTER TABLE user_identities ADD COLUMN user_uuid BINARY(16) NULL AFTER user_id;

UPDATE user_identities AS child
JOIN users ON users.id = child.user_id
SET child.user_uuid = users.user_id;

ALTER TABLE user_identities DROP FOREIGN KEY fk_user_identities_user;

ALTER TABLE user_identities
    DROP COLUMN user_id,
    CHANGE COLUMN user_uuid user_id BINARY(16) NOT NULL,
    ADD KEY ix_user_identities_user (user_id),
    ADD CONSTRAINT fk_user_identities_user FOREIGN KEY (user_id)
        REFERENCES users (user_id) ON DELETE CASCADE;

ALTER TABLE user_sessions ADD COLUMN user_uuid BINARY(16) NULL AFTER user_id;

UPDATE user_sessions AS child
JOIN users ON users.id = child.user_id
SET child.user_uuid = users.user_id;

ALTER TABLE user_sessions DROP FOREIGN KEY fk_user_sessions_user;

ALTER TABLE user_sessions
    DROP COLUMN user_id,
    CHANGE COLUMN user_uuid user_id BINARY(16) NOT NULL,
    ADD KEY ix_user_sessions_user (user_id),
    ADD CONSTRAINT fk_user_sessions_user FOREIGN KEY (user_id)
        REFERENCES users (user_id) ON DELETE CASCADE;

ALTER TABLE wrong_word_books ADD COLUMN user_uuid BINARY(16) NULL AFTER user_id;

UPDATE wrong_word_books AS child
JOIN users ON users.id = child.user_id
SET child.user_uuid = users.user_id;

ALTER TABLE wrong_word_books DROP FOREIGN KEY fk_wrong_word_books_user;

ALTER TABLE wrong_word_books
    DROP COLUMN user_id,
    CHANGE COLUMN user_uuid user_id BINARY(16) NOT NULL,
    ADD UNIQUE KEY uq_wrong_word_books_user (user_id),
    ADD CONSTRAINT fk_wrong_word_books_user FOREIGN KEY (user_id)
        REFERENCES users (user_id) ON DELETE CASCADE;

ALTER TABLE apple_subscriptions ADD COLUMN user_uuid BINARY(16) NULL AFTER user_id;

UPDATE apple_subscriptions AS child
JOIN users ON users.id = child.user_id
SET child.user_uuid = users.user_id;

ALTER TABLE apple_subscriptions DROP FOREIGN KEY fk_apple_subscriptions_user;

ALTER TABLE apple_subscriptions
    DROP COLUMN user_id,
    CHANGE COLUMN user_uuid user_id BINARY(16) NOT NULL,
    ADD KEY ix_apple_subscriptions_user (user_id),
    ADD CONSTRAINT fk_apple_subscriptions_user FOREIGN KEY (user_id)
        REFERENCES users (user_id) ON DELETE CASCADE;

ALTER TABLE user_recovery_keys ADD COLUMN user_uuid BINARY(16) NULL AFTER user_id;

UPDATE user_recovery_keys AS child
JOIN users ON users.id = child.user_id
SET child.user_uuid = users.user_id;

ALTER TABLE user_recovery_keys DROP FOREIGN KEY fk_recovery_key_user;

ALTER TABLE user_recovery_keys
    DROP COLUMN user_id,
    CHANGE COLUMN user_uuid user_id BINARY(16) NOT NULL,
    ADD UNIQUE KEY uq_user_recovery_keys_user (user_id),
    ADD CONSTRAINT fk_recovery_key_user FOREIGN KEY (user_id)
        REFERENCES users (user_id) ON DELETE CASCADE;
