\set ON_ERROR_STOP on
\getenv api_password API_PASSWORD
BEGIN;
CREATE ROLE bike_api LOGIN PASSWORD :'api_password';
REVOKE ALL ON DATABASE bikes FROM PUBLIC;
GRANT CONNECT ON DATABASE bikes TO bike_api;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
ALTER DEFAULT PRIVILEGES REVOKE EXECUTE ON FUNCTIONS FROM PUBLIC;
\i /sql/schema.sql
\i /sql/logic.sql
\i /sql/generate.sql
\i /sql/migration.sql
\i /sql/views.sql
\i /sql/indexes.sql
\i /sql/grants.sql
COMMIT;
ANALYZE;
