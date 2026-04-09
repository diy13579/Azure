"""
Configuration for the Kusto Query Agent.

All settings can be overridden via environment variables.
No secrets should be committed — use environment variables or Managed Identity.
"""

import os

# ---------------------------------------------------------------------------
# Azure Data Explorer (Kusto) settings
# ---------------------------------------------------------------------------

# Full cluster URI, e.g. "https://mycluster.eastus.kusto.windows.net"
KUSTO_CLUSTER = os.environ.get("KUSTO_CLUSTER", "")

# Default database to query
KUSTO_DATABASE = os.environ.get("KUSTO_DATABASE", "")

# ---------------------------------------------------------------------------
# Azure OpenAI settings
# ---------------------------------------------------------------------------

# Azure OpenAI endpoint, e.g. "https://myopenai.openai.azure.com/"
AZURE_OPENAI_ENDPOINT = os.environ.get("AZURE_OPENAI_ENDPOINT", "")

# Azure OpenAI API key (leave empty to use DefaultAzureCredential / Managed Identity)
AZURE_OPENAI_API_KEY = os.environ.get("AZURE_OPENAI_API_KEY", "")

# Deployment name for the chat model (e.g. "gpt-4o", "gpt-4")
AZURE_OPENAI_DEPLOYMENT = os.environ.get("AZURE_OPENAI_DEPLOYMENT", "gpt-4o")

# API version for Azure OpenAI
AZURE_OPENAI_API_VERSION = os.environ.get("AZURE_OPENAI_API_VERSION", "2024-02-15-preview")

# ---------------------------------------------------------------------------
# Agent behaviour settings
# ---------------------------------------------------------------------------

# Maximum number of tool-call retries when a KQL query fails
MAX_QUERY_RETRIES = int(os.environ.get("MAX_QUERY_RETRIES", "2"))

# Maximum rows returned from a single Kusto query (safety cap)
MAX_RESULT_ROWS = int(os.environ.get("MAX_RESULT_ROWS", "200"))

# Maximum number of conversation turns kept in memory
MAX_CONVERSATION_TURNS = int(os.environ.get("MAX_CONVERSATION_TURNS", "20"))

# ---------------------------------------------------------------------------
# FastAPI server settings (used by main.py when run as an API server)
# ---------------------------------------------------------------------------

API_HOST = os.environ.get("API_HOST", "0.0.0.0")
API_PORT = int(os.environ.get("API_PORT", "8000"))

# Comma-separated list of allowed CORS origins for the API server.
# Default to localhost only; override in production with your actual origin(s).
API_CORS_ORIGINS: list[str] = [
    o.strip()
    for o in os.environ.get("API_CORS_ORIGINS", "http://localhost:3000,http://localhost:8080").split(",")
    if o.strip()
]


def validate() -> None:
    """Raise ValueError if any required configuration is missing."""
    missing = []
    if not KUSTO_CLUSTER:
        missing.append("KUSTO_CLUSTER")
    if not KUSTO_DATABASE:
        missing.append("KUSTO_DATABASE")
    if not AZURE_OPENAI_ENDPOINT:
        missing.append("AZURE_OPENAI_ENDPOINT")
    if missing:
        raise ValueError(
            "Missing required environment variable(s): "
            + ", ".join(missing)
            + ". See agent/README.md for configuration instructions."
        )
