-- GrandStay V25: optional local database/account setup (MySQL 8.0).
-- Recommended demo installation: database/import_demo.py --apply --user root.
-- The importer creates the empty demo schema automatically. This script does not import data.
-- Run as a MySQL administrator. No DROP, DELETE or password change is performed.
CREATE DATABASE IF NOT EXISTS grandstay_demo_v24
  CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;

-- OPTIONAL: if grandstay_app does not exist, replace the password placeholder
-- with a strong local password, then uncomment the corresponding CREATE USER.
-- CREATE USER IF NOT EXISTS 'grandstay_app'@'localhost' IDENTIFIED BY 'REPLACE_WITH_LOCAL_STRONG_PASSWORD';
-- CREATE USER IF NOT EXISTS 'grandstay_app'@'127.0.0.1' IDENTIFIED BY 'REPLACE_WITH_LOCAL_STRONG_PASSWORD';

-- OPTIONAL: uncomment GRANT for the existing account/host that the app uses.
-- If a different schema name was chosen, adjust the schema name before executing.
-- GRANT SELECT, INSERT, UPDATE, DELETE, CREATE, ALTER, INDEX, REFERENCES ON grandstay_demo_v24.* TO 'grandstay_app'@'localhost';
-- GRANT SELECT, INSERT, UPDATE, DELETE, CREATE, ALTER, INDEX, REFERENCES ON grandstay_demo_v24.* TO 'grandstay_app'@'127.0.0.1';
-- Existing installations keep their database name, user, and password.
-- Configure .env separately; never save real passwords in this tracked file.
