-- SmartSkuli PostgreSQL bootstrap script
-- Creates a dedicated non-superuser application role (`smartskuli_app`)
-- so PostgreSQL Row-Level Security (RLS) policies are STRICTLY enforced
-- at runtime (superusers bypass RLS in PostgreSQL).

DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = 'smartskuli_app') THEN
        CREATE ROLE smartskuli_app LOGIN PASSWORD 'smartskuli_app_pass' NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS;
    END IF;
END
$$;

GRANT CONNECT ON DATABASE smartskuli TO smartskuli_app;
GRANT USAGE ON SCHEMA public TO smartskuli_app;

-- Automatically grant DML permissions on all future tables/sequences created by migrations
ALTER DEFAULT PRIVILEGES IN SCHEMA public
    GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO smartskuli_app;

ALTER DEFAULT PRIVILEGES IN SCHEMA public
    GRANT USAGE, SELECT ON SEQUENCES TO smartskuli_app;
