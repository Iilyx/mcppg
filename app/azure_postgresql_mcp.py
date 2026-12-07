"""
Copyright (c) Microsoft Corporation.
Licensed under the MIT License.

MCP helpers for Azure Database for PostgreSQL - Flexible Server
(adapted from Azure-Samples / azure-postgresql-mcp).
"""

from __future__ import annotations

import json
import logging
import urllib.parse

import psycopg
from azure.identity import DefaultAzureCredential
from azure.mgmt.postgresqlflexibleservers import PostgreSQLManagementClient

from app.config import Settings, get_settings

logger = logging.getLogger("azure_postgresql_mcp")
logger.setLevel(logging.INFO)


class AzurePostgreSQLMCP:
    """PostgreSQL tools used by the MCP server."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.aad_in_use = self.settings.azure_use_aad
        self.dbhost = self.settings.pg_host
        self.dbport = self.settings.pg_port
        self.dbuser = urllib.parse.quote(self.settings.pg_user)
        self.default_database = self.settings.pg_database

        if self.aad_in_use:
            self.subscription_id = self.settings.azure_subscription_id
            self.resource_group_name = self.settings.azure_resource_group
            self.server_name = (
                self.dbhost.split(".", 1)[0] if "." in self.dbhost else self.dbhost
            )
            self.credential = DefaultAzureCredential()
            self.postgresql_client = PostgreSQLManagementClient(
                self.credential, self.subscription_id
            )
        else:
            self.credential = None
            self.postgresql_client = None

        self.password = self.get_password()

    def get_password(self) -> str:
        if self.aad_in_use:
            assert self.credential is not None
            return self.credential.get_token(
                "https://ossrdbms-aad.database.windows.net/.default"
            ).token
        assert self.settings.pg_password is not None
        return self.settings.pg_password

    def refresh_password_if_needed(self) -> None:
        """Refresh Entra token before long-lived HTTP sessions."""
        if self.aad_in_use:
            self.password = self.get_password()

    def get_dbs_resource_uri(self) -> str:
        dbhost_normalized = (
            self.dbhost.split(".", 1)[0] if "." in self.dbhost else self.dbhost
        )
        return f"flexpg://{dbhost_normalized}/databases"

    def get_connection_uri(self, dbname: str) -> str:
        return (
            f"host={self.dbhost} port={self.dbport} dbname={dbname} "
            f"user={self.dbuser} password={self.password}"
        )

    def get_databases_internal(self) -> str:
        try:
            self.refresh_password_if_needed()
            with psycopg.connect(self.get_connection_uri("postgres")) as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        "SELECT datname FROM pg_database WHERE datistemplate = false;"
                    )
                    colnames = [desc[0] for desc in cur.description]
                    dbs = cur.fetchall()
                    return json.dumps(
                        {
                            "columns": str(colnames),
                            "rows": "".join(str(row) for row in dbs),
                        }
                    )
        except Exception as e:
            logger.error("Error listing databases: %s", e)
            return json.dumps({"error": str(e)})

    def get_databases_resource(self) -> str:
        return self.get_databases_internal()

    def get_databases(self) -> str:
        """Gets the list of all the databases in a server instance."""
        return self.get_databases_internal()

    def get_schemas(self, database: str) -> str:
        """Gets schemas of all the tables in the given database."""
        try:
            self.refresh_password_if_needed()
            with psycopg.connect(self.get_connection_uri(database)) as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        "SELECT table_name, column_name, data_type "
                        "FROM information_schema.columns "
                        "WHERE table_schema = 'public' "
                        "ORDER BY table_name, ordinal_position;"
                    )
                    colnames = [desc[0] for desc in cur.description]
                    tables = cur.fetchall()
                    return json.dumps(
                        {
                            "columns": str(colnames),
                            "rows": "".join(str(row) for row in tables),
                        }
                    )
        except Exception as e:
            logger.error("Error getting schemas: %s", e)
            return json.dumps({"error": str(e)})

    def query_data(self, dbname: str, s: str) -> str:
        """Runs read queries on a database."""
        try:
            self.refresh_password_if_needed()
            with psycopg.connect(self.get_connection_uri(dbname)) as conn:
                with conn.cursor() as cur:
                    cur.execute(s)
                    rows = cur.fetchall()
                    colnames = [desc[0] for desc in cur.description]
                    return json.dumps(
                        {
                            "columns": str(colnames),
                            "rows": ",".join(str(row) for row in rows),
                        }
                    )
        except Exception as e:
            logger.error("Error running query: %s", e)
            return json.dumps({"error": str(e)})

    def exec_and_commit(self, dbname: str, s: str) -> str:
        try:
            self.refresh_password_if_needed()
            with psycopg.connect(self.get_connection_uri(dbname)) as conn:
                with conn.cursor() as cur:
                    cur.execute(s)
                    conn.commit()
            return json.dumps({"ok": True})
        except Exception as e:
            logger.error("Error executing statement: %s", e)
            return json.dumps({"error": str(e)})

    def update_values(self, dbname: str, s: str) -> str:
        """Updates or inserts values into a table."""
        return self.exec_and_commit(dbname, s)

    def create_table(self, dbname: str, s: str) -> str:
        """Creates a table in a database."""
        return self.exec_and_commit(dbname, s)

    def drop_table(self, dbname: str, s: str) -> str:
        """Drops a table in a database."""
        return self.exec_and_commit(dbname, s)

    def get_server_config(self) -> str:
        """Gets Azure PostgreSQL flexible server configuration (Entra only)."""
        if not self.aad_in_use:
            raise NotImplementedError(
                "This tool is available only with Microsoft Entra ID"
            )
        assert self.postgresql_client is not None
        try:
            server = self.postgresql_client.servers.get(
                self.resource_group_name, self.server_name
            )
            return json.dumps(
                {
                    "server": {
                        "name": server.name,
                        "location": server.location,
                        "version": server.version,
                        "sku": server.sku.name if server.sku else None,
                        "storage_profile": {
                            "storage_size_gb": (
                                server.storage.storage_size_gb
                                if server.storage
                                else None
                            ),
                            "backup_retention_days": (
                                server.backup.backup_retention_days
                                if server.backup
                                else None
                            ),
                            "geo_redundant_backup": (
                                server.backup.geo_redundant_backup
                                if server.backup
                                else None
                            ),
                        },
                    },
                }
            )
        except Exception as e:
            logger.error("Failed to get PostgreSQL server configuration: %s", e)
            raise

    def get_server_parameter(self, parameter_name: str) -> str:
        """Gets a server parameter value (Entra only)."""
        if not self.aad_in_use:
            raise NotImplementedError(
                "This tool is available only with Microsoft Entra ID"
            )
        assert self.postgresql_client is not None
        try:
            configuration = self.postgresql_client.configurations.get(
                self.resource_group_name, self.server_name, parameter_name
            )
            return json.dumps(
                {"param": configuration.name, "value": configuration.value}
            )
        except Exception as e:
            logger.error(
                "Failed to get PostgreSQL server parameter '%s': %s",
                parameter_name,
                e,
            )
            raise

    def health_check(self) -> dict:
        """Simple connectivity probe for the FastAPI /health endpoint."""
        self.refresh_password_if_needed()
        with psycopg.connect(
            self.get_connection_uri(self.default_database),
            connect_timeout=5,
        ) as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT 1;")
                cur.fetchone()
        return {
            "status": "ok",
            "host": self.dbhost,
            "database": self.default_database,
            "aad": self.aad_in_use,
        }
