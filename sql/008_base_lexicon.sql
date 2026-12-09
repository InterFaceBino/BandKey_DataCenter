CREATE TABLE IF NOT EXISTS base_lexicon_releases (
    revision BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    version VARCHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    items JSON NOT NULL,
    PRIMARY KEY (revision),
    UNIQUE KEY uq_base_lexicon_version (version)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS base_lexicon_publication_lock (
    id TINYINT UNSIGNED NOT NULL PRIMARY KEY
) ENGINE=InnoDB;

INSERT IGNORE INTO base_lexicon_publication_lock (id) VALUES (1);
