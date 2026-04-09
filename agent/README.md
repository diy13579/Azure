# Kusto Query Agent

An AI agent that accepts natural-language questions, translates them into **Kusto Query Language (KQL)**, executes the queries against **Azure Data Explorer (ADX)** or **Log Analytics**, and returns a plain-language analysis of the results.

---

## Project Structure

```
agent/
├── config.py        # All settings, read from environment variables
├── schema_docs.py   # Table/column descriptions injected into the LLM prompt
├── kusto_tool.py    # Kusto query execution + OpenAI function-calling schema
├── agent.py         # Agent orchestration: LLM + tool loop + conversation history
├── main.py          # Entry point: interactive CLI or FastAPI REST server
└── requirements.txt # Python dependencies
```

---

## Prerequisites

| Requirement | Notes |
|---|---|
| Python 3.9+ | Tested with 3.11 |
| Azure Data Explorer cluster | Any ADX cluster or Log Analytics workspace |
| Azure OpenAI resource | Deployment of `gpt-4o` or `gpt-4` |
| Authentication | Managed Identity (Azure) **or** `az login` (local) **or** service-principal env vars |

---

## Quickstart

### 1. Install dependencies

```bash
cd agent
pip install -r requirements.txt
```

### 2. Configure environment variables

```bash
# Required
export KUSTO_CLUSTER="https://<your-cluster>.kusto.windows.net"
export KUSTO_DATABASE="<your-database>"
export AZURE_OPENAI_ENDPOINT="https://<your-openai-resource>.openai.azure.com/"
export AZURE_OPENAI_DEPLOYMENT="gpt-4o"

# Choose ONE authentication method for Azure OpenAI:
# Option A — API key
export AZURE_OPENAI_API_KEY="<your-api-key>"
# Option B — Managed Identity / az login (leave AZURE_OPENAI_API_KEY unset)

# Service-principal auth for Kusto (if not using Managed Identity / az login)
export AZURE_TENANT_ID="<tenant-id>"
export AZURE_CLIENT_ID="<client-id>"
export AZURE_CLIENT_SECRET="<client-secret>"
```

### 3. Update the schema documentation

Edit `schema_docs.py` and replace the example tables with your actual ADX / Log Analytics tables and columns. The richer the schema descriptions, the better the generated KQL.

### 4. Run the interactive CLI

```bash
python main.py
```

Example session:
```
=== Kusto Query Agent ===
You: Show me the top 5 VMs by average CPU usage in the last hour

Agent: Here are the top 5 VMs by average CPU usage over the last hour:

| Computer         | Avg CPU (%) |
|------------------|-------------|
| vm-prod-01       | 87.3        |
| vm-prod-02       | 74.1        |
| vm-staging-03    | 61.8        |
| vm-dev-01        | 45.2        |
| vm-test-02       | 38.9        |

vm-prod-01 is the most CPU-intensive machine at 87.3% average utilization,
which may warrant investigation.

You: Now filter to only Linux VMs
Agent: ...
```

### 5. Run as a REST API

```bash
python main.py --api
# Server starts on http://0.0.0.0:8000
```

#### API Endpoints

| Method | Path | Description |
|--------|------|-------------|
| `GET`  | `/health` | Health check |
| `POST` | `/chat`   | Send a message and get a reply |
| `POST` | `/reset`  | Clear conversation history for a session |

#### Example `POST /chat` request

```json
{
  "message": "How many failed login events were there in the last 24 hours?",
  "session_id": "user-abc"
}
```

Response:
```json
{
  "reply": "There were 342 failed login events (EventID 4625) in the last 24 hours...",
  "session_id": "user-abc"
}
```

---

## Configuration Reference

All settings are in `config.py` and can be overridden via environment variables:

| Variable | Default | Description |
|---|---|---|
| `KUSTO_CLUSTER` | *(required)* | Full ADX cluster URI |
| `KUSTO_DATABASE` | *(required)* | Default database |
| `AZURE_OPENAI_ENDPOINT` | *(required)* | Azure OpenAI endpoint |
| `AZURE_OPENAI_DEPLOYMENT` | `gpt-4o` | Model deployment name |
| `AZURE_OPENAI_API_KEY` | *(empty)* | API key (leave empty for Managed Identity) |
| `AZURE_OPENAI_API_VERSION` | `2024-02-15-preview` | API version |
| `MAX_QUERY_RETRIES` | `2` | Retry count on KQL errors |
| `MAX_RESULT_ROWS` | `200` | Max rows returned per query |
| `MAX_CONVERSATION_TURNS` | `20` | Conversation turns kept in memory |
| `API_HOST` | `0.0.0.0` | API server bind host |
| `API_PORT` | `8000` | API server port |

---

## Authentication

The agent uses [`DefaultAzureCredential`](https://learn.microsoft.com/azure/developer/python/sdk/authentication-overview) from `azure-identity`, which automatically picks up credentials in this order:

1. **Environment variables** (`AZURE_CLIENT_ID`, `AZURE_CLIENT_SECRET`, `AZURE_TENANT_ID`)
2. **Managed Identity** (when running on Azure VMs, App Service, AKS, etc.)
3. **Azure CLI** (`az login`) — recommended for local development

No secrets need to be stored in code.

---

## Extending the Agent

### Add new tables
Edit `schema_docs.py` and add a section describing the new table, its columns, and an example KQL query.

### Auto-discover schema
Replace the static `SCHEMA_DOCS` with a call to the Kusto management API:
```python
from azure.kusto.data import KustoClient
response = client.execute(database, ".show tables details")
```

### Add more tools
Define additional tools in `kusto_tool.py` following the same `KUSTO_TOOL_SCHEMA` pattern, register them in `agent.py`'s `tools` list, and add a branch in `dispatch_tool_call`.

### Deploy to Azure
- Package as a Docker container and deploy to **Azure Container Apps** or **AKS**.
- Assign a **User-Assigned Managed Identity** with:
  - `Viewer` role on the ADX database (read-only).
  - `Cognitive Services OpenAI User` role on the Azure OpenAI resource.
