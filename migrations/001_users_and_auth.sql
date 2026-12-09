-- Upgrade an EXISTING portfolio_db (the version that only had the `contacts` table).
-- The app runs the same upgrade automatically on startup; use this file if you prefer to do it by hand.
USE portfolio_db;

CREATE TABLE IF NOT EXISTS users (
    id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(100) NOT NULL,
    email VARCHAR(254) NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    role VARCHAR(20) NOT NULL DEFAULT 'user',
    is_active TINYINT(1) NOT NULL DEFAULT 1,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    last_login_at DATETIME NULL,
    UNIQUE KEY ix_users_email (email)
);

ALTER TABLE contacts ADD COLUMN user_id INT NULL;
ALTER TABLE contacts
    ADD CONSTRAINT fk_contacts_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE SET NULL;
