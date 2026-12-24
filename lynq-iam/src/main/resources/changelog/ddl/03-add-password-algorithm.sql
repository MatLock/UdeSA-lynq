--liquibase formatted sql

-- An encoded Argon2id hash takes about 105 characters with its {argon2} prefix;
-- a BCrypt one takes 60.
--changeset lynq:03-widen-users-password
ALTER TABLE lynq_iam_db.users MODIFY COLUMN password VARCHAR(255) NOT NULL;

-- Derived from the hash by MySQL, so it can never disagree with it and the
-- service does not have to write it. Once no row says BCRYPT, the BCrypt encoder
-- and this column can be removed.
--changeset lynq:03-add-users-password-algorithm
ALTER TABLE lynq_iam_db.users ADD COLUMN password_algorithm VARCHAR(10)
    GENERATED ALWAYS AS (
        CASE
            WHEN password LIKE '{argon2}%' THEN 'ARGON2'
            WHEN password LIKE '$2%' THEN 'BCRYPT'
            ELSE 'UNKNOWN'
        END
    ) VIRTUAL;
