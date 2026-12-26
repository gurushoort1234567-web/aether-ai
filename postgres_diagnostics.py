"""Read-only PostgreSQL diagnostics for the authenticated AETHER admin."""

import json
import os

from mcp.server.fastmcp import Context


REQUIRED_TABLES = {
    "users",
    "tasks",
    "task_events",
    "memories",
    "user_preferences",
    "reminders",
}


def register_postgres_diagnostics(mcp, authenticate_profile):
    @mcp.tool()
    def diagnose_postgres_connection(ctx: Context) -> str:
        """Verify the configured PostgreSQL connection and AETHER tables.

        Admin-only and strictly read-only. Never returns the connection URL,
        credentials, profile identifiers, or SQL exception details.
        """
        profile = authenticate_profile(ctx)
        if profile is None:
            return json.dumps({"status": "unauthorized",
                               "error": "Valid profile token required."})
        if profile.get("role") != "admin":
            return json.dumps({"status": "forbidden",
                               "error": "Admin privileges are required."})

        database_url = os.environ.get("DATABASE_URL", "").strip()
        if not database_url:
            return json.dumps({"status": "not_configured",
                               "database_backend": "unknown"})
        if not database_url.startswith(("postgresql://", "postgres://")):
            return json.dumps({"status": "invalid_configuration",
                               "database_backend": "unknown"})

        try:
            import psycopg

            with psycopg.connect(
                database_url,
                connect_timeout=5,
                options="-c default_transaction_read_only=on",
                application_name="aether-readonly-diagnostic",
            ) as conn:
                # Explicit transaction-level guard in addition to the
                # read-only session option. No INSERT/UPDATE/DDL is issued.
                conn.execute("SET TRANSACTION READ ONLY")
                identity = conn.execute(
                    """SELECT current_database(), current_schema(),
                              current_setting('server_version')"""
                ).fetchone()
                table_rows = conn.execute(
                    """SELECT table_name FROM information_schema.tables
                       WHERE table_schema = current_schema()
                         AND table_type = 'BASE TABLE'"""
                ).fetchall()

            found_tables = {row[0] for row in table_rows}
            missing_tables = sorted(REQUIRED_TABLES - found_tables)
            return json.dumps({
                "status": "connected" if not missing_tables
                          else "connected_schema_incomplete",
                "database_backend": "postgresql",
                "database": identity[0],
                "schema": identity[1],
                "postgresql_version": identity[2],
                "required_tables_found": sorted(REQUIRED_TABLES & found_tables),
                "missing_tables": missing_tables,
                "read_only": True,
            }, ensure_ascii=False)
        except Exception as exc:
            return json.dumps({
                "status": "connection_error",
                "database_backend": "postgresql",
                "error_type": type(exc).__name__,
                "read_only": True,
                "details": "Connection details are intentionally hidden.",
            }, ensure_ascii=False)

    return diagnose_postgres_connection
