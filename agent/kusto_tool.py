"""
Kusto query execution tool.

Provides run_kusto_query() which the agent calls as a function/tool.
Authentication uses DefaultAzureCredential, which supports:
  - Managed Identity (when running on Azure)
  - Azure CLI login (az login) for local development
  - Environment variables AZURE_CLIENT_ID / AZURE_CLIENT_SECRET / AZURE_TENANT_ID
    for service-principal auth without a secret in code.
"""

from __future__ import annotations

import json
import logging
from typing import Any

from azure.identity import DefaultAzureCredential
from azure.kusto.data import KustoClient, KustoConnectionStringBuilder
from azure.kusto.data.exceptions import KustoServiceError

import config

logger = logging.getLogger(__name__)


def _build_client(cluster: str) -> KustoClient:
    """Build an authenticated KustoClient for *cluster*."""
    credential = DefaultAzureCredential()
    kcsb = KustoConnectionStringBuilder.with_azure_token_credential(cluster, credential)
    return KustoClient(kcsb)


def run_kusto_query(
    kql: str,
    cluster: str | None = None,
    database: str | None = None,
) -> dict[str, Any]:
    """Execute *kql* against the given ADX *cluster* / *database*.

    Parameters
    ----------
    kql:
        The KQL query string to execute.
    cluster:
        Full ADX cluster URI (defaults to ``config.KUSTO_CLUSTER``).
    database:
        Database name to query (defaults to ``config.KUSTO_DATABASE``).

    Returns
    -------
    dict with keys:
        - ``columns`` (list[str])  — ordered list of column names.
        - ``rows``    (list[list]) — rows as lists of Python-native values.
        - ``row_count`` (int)      — total number of rows returned.
        - ``truncated`` (bool)     — True if the result was capped at MAX_RESULT_ROWS.
        - ``error``   (str | None) — error message if the query failed, else None.
    """
    cluster = cluster or config.KUSTO_CLUSTER
    database = database or config.KUSTO_DATABASE

    result: dict[str, Any] = {
        "columns": [],
        "rows": [],
        "row_count": 0,
        "truncated": False,
        "error": None,
    }

    try:
        client = _build_client(cluster)
        response = client.execute(database, kql)
        primary = response.primary_results[0]

        result["columns"] = [col.column_name for col in primary.columns]

        rows = []
        for row in primary.rows:
            rows.append([_to_serializable(v) for v in row])
            if len(rows) >= config.MAX_RESULT_ROWS:
                result["truncated"] = True
                break

        result["rows"] = rows
        result["row_count"] = len(rows)

        logger.info(
            "Kusto query returned %d row(s)%s",
            result["row_count"],
            " (truncated)" if result["truncated"] else "",
        )

    except KustoServiceError as exc:
        logger.warning("Kusto service error: %s", exc)
        result["error"] = str(exc)
    except Exception as exc:  # noqa: BLE001
        logger.error("Unexpected error executing Kusto query: %s", exc)
        result["error"] = str(exc)

    return result


def _to_serializable(value: Any) -> Any:
    """Convert Kusto result values to JSON-serializable Python types."""
    if value is None:
        return None
    # datetime objects → ISO-8601 string
    if hasattr(value, "isoformat"):
        return value.isoformat()
    # timedelta (Kusto timespan) → total seconds
    if hasattr(value, "total_seconds"):
        return value.total_seconds()
    # Already a basic type
    if isinstance(value, (bool, int, float, str)):
        return value
    # Fallback: stringify
    return str(value)


# ---------------------------------------------------------------------------
# OpenAI function-calling schema for this tool
# ---------------------------------------------------------------------------

KUSTO_TOOL_SCHEMA: dict[str, Any] = {
    "type": "function",
    "function": {
        "name": "run_kusto_query",
        "description": (
            "Execute a Kusto Query Language (KQL) query against Azure Data Explorer "
            "and return the results as structured data. "
            "Use this tool whenever you need to retrieve data to answer the user's question."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "kql": {
                    "type": "string",
                    "description": "The KQL query to execute.",
                },
                "cluster": {
                    "type": "string",
                    "description": (
                        "Optional. Full ADX cluster URI "
                        "(e.g. 'https://mycluster.eastus.kusto.windows.net'). "
                        "Omit to use the default cluster."
                    ),
                },
                "database": {
                    "type": "string",
                    "description": (
                        "Optional. Database name to query. "
                        "Omit to use the default database."
                    ),
                },
            },
            "required": ["kql"],
        },
    },
}


def dispatch_tool_call(name: str, arguments_json: str) -> str:
    """Dispatch a tool call from the LLM and return a JSON string result."""
    if name != "run_kusto_query":
        return json.dumps({"error": f"Unknown tool: {name}"})

    try:
        args = json.loads(arguments_json)
    except json.JSONDecodeError as exc:
        return json.dumps({"error": f"Invalid JSON arguments: {exc}"})

    result = run_kusto_query(
        kql=args.get("kql", ""),
        cluster=args.get("cluster"),
        database=args.get("database"),
    )
    return json.dumps(result, default=str)
