-- Tables for content that is edited from the admin pages.
-- The app creates these automatically on startup and imports data.json ONCE the first time.
-- Use this file only if you prefer to create the tables by hand (then start the app to import the content).
USE portfolio_db;

CREATE TABLE IF NOT EXISTS site_settings (
    id INT NOT NULL PRIMARY KEY,
    name VARCHAR(100) NOT NULL DEFAULT '',
    short_name VARCHAR(60) NOT NULL DEFAULT '',
    initials VARCHAR(4) NOT NULL DEFAULT '',
    role VARCHAR(100) NOT NULL DEFAULT '',
    tagline VARCHAR(300) NOT NULL DEFAULT '',
    open_to VARCHAR(120) NOT NULL DEFAULT '',
    email VARCHAR(254) NOT NULL DEFAULT '',
    github VARCHAR(300) NOT NULL DEFAULT '',
    linkedin VARCHAR(300) NOT NULL DEFAULT '',
    about TEXT NOT NULL,
    strip VARCHAR(300) NOT NULL DEFAULT '',
    photo VARCHAR(255) NOT NULL DEFAULT '',
    resume VARCHAR(255) NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS projects (
    id INT AUTO_INCREMENT PRIMARY KEY,
    position INT NOT NULL DEFAULT 0,
    title VARCHAR(120) NOT NULL,
    description TEXT NOT NULL,
    category VARCHAR(40) NOT NULL DEFAULT '',
    status VARCHAR(40) NOT NULL DEFAULT '',
    tech VARCHAR(300) NOT NULL DEFAULT '',
    highlights TEXT NOT NULL,
    github VARCHAR(300) NOT NULL DEFAULT '',
    demo VARCHAR(300) NOT NULL DEFAULT '',
    image VARCHAR(255) NOT NULL DEFAULT '',
    featured TINYINT(1) NOT NULL DEFAULT 0,
    INDEX ix_projects_position (position)
);

CREATE TABLE IF NOT EXISTS skill_groups (
    id INT AUTO_INCREMENT PRIMARY KEY,
    position INT NOT NULL DEFAULT 0,
    name VARCHAR(60) NOT NULL,
    items VARCHAR(400) NOT NULL DEFAULT '',
    INDEX ix_skill_groups_position (position)
);

CREATE TABLE IF NOT EXISTS experience (
    id INT AUTO_INCREMENT PRIMARY KEY,
    position INT NOT NULL DEFAULT 0,
    kind VARCHAR(12) NOT NULL DEFAULT 'work',
    title VARCHAR(120) NOT NULL,
    org VARCHAR(160) NOT NULL DEFAULT '',
    period VARCHAR(60) NOT NULL DEFAULT '',
    points TEXT NOT NULL,
    INDEX ix_experience_position (position)
);

CREATE TABLE IF NOT EXISTS certifications (
    id INT AUTO_INCREMENT PRIMARY KEY,
    position INT NOT NULL DEFAULT 0,
    title VARCHAR(160) NOT NULL,
    issuer VARCHAR(120) NOT NULL DEFAULT '',
    year VARCHAR(10) NOT NULL DEFAULT '',
    url VARCHAR(300) NOT NULL DEFAULT '',
    INDEX ix_certifications_position (position)
);
