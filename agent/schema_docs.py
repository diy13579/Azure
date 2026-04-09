"""
Schema documentation for the LLM system prompt.

Describe every table and its columns that the agent is allowed to query.
The richer this description, the better the generated KQL will be.

Update SCHEMA_DOCS to match your actual ADX / Log Analytics tables.
"""

# ---------------------------------------------------------------------------
# Example schema — replace with your real tables and columns.
# ---------------------------------------------------------------------------

SCHEMA_DOCS = """
## Available Kusto Tables

### Perf
Stores Azure Monitor performance counters collected from Azure VMs and other resources.

Columns:
- TimeGenerated (datetime) — UTC timestamp when the record was collected.
- Computer (string)        — Hostname / VM name.
- ObjectName (string)      — Performance object (e.g. "Processor", "LogicalDisk").
- CounterName (string)     — Counter name (e.g. "% Processor Time", "Free Megabytes").
- InstanceName (string)    — Counter instance (e.g. "_Total", "C:").
- CounterValue (real)      — Numeric value of the counter.
- SourceSystem (string)    — Source (e.g. "OpsManager", "Azure").

Example KQL:
    Perf
    | where TimeGenerated > ago(1h)
    | where CounterName == "% Processor Time" and InstanceName == "_Total"
    | summarize avg(CounterValue) by Computer
    | top 5 by avg_CounterValue desc

---

### Heartbeat
One record per agent heartbeat (typically every minute). Useful for availability checks.

Columns:
- TimeGenerated (datetime) — Timestamp of the heartbeat.
- Computer (string)        — Agent hostname.
- OSType (string)          — "Windows" or "Linux".
- OSName (string)          — OS display name.
- Version (string)         — Agent version.
- Category (string)        — Agent category.
- ResourceId (string)      — Azure Resource ID.
- ComputerEnvironment (string) — "Azure" or "Non-Azure".

Example KQL:
    Heartbeat
    | where TimeGenerated > ago(5m)
    | summarize LastSeen=max(TimeGenerated) by Computer
    | where LastSeen < ago(2m)

---

### AzureActivity
Azure subscription activity log events (ARM control-plane operations).

Columns:
- TimeGenerated (datetime) — Timestamp of the activity.
- Caller (string)          — UPN / service principal that performed the action.
- OperationName (string)   — Operation name (e.g. "Microsoft.Compute/virtualMachines/write").
- ResourceGroup (string)   — Resource group name.
- ResourceId (string)      — Full Azure Resource ID.
- ActivityStatus (string)  — "Succeeded", "Failed", "Started".
- Level (string)           — "Informational", "Warning", "Error", "Critical".
- Properties (dynamic)     — Additional JSON properties.

Example KQL:
    AzureActivity
    | where TimeGenerated > ago(24h)
    | where ActivityStatus == "Failed"
    | summarize count() by OperationName, Caller
    | top 10 by count_ desc

---

### SecurityEvent
Windows Security Event Log records forwarded to Log Analytics.

Columns:
- TimeGenerated (datetime) — Timestamp of the event.
- Computer (string)        — Source computer.
- EventID (int)            — Windows Event ID (e.g. 4624 = logon, 4625 = failed logon).
- Account (string)         — Account involved in the event.
- AccountType (string)     — "User", "Computer", etc.
- Activity (string)        — Human-readable description of the Event ID.
- IpAddress (string)       — Source IP address (if applicable).
- LogonType (int)          — Logon type code.

Example KQL:
    SecurityEvent
    | where TimeGenerated > ago(1h)
    | where EventID == 4625
    | summarize FailedLogons=count() by Account, IpAddress
    | top 10 by FailedLogons desc

---

### AzureMetrics
Azure resource metrics (e.g. VM CPU, storage IOPS) stored in Log Analytics.

Columns:
- TimeGenerated (datetime) — Metric collection time.
- ResourceId (string)      — Azure Resource ID of the monitored resource.
- MetricName (string)      — Name of the metric (e.g. "Percentage CPU").
- Namespace (string)       — Metric namespace (e.g. "Microsoft.Compute/virtualMachines").
- Average (real)           — Average metric value over the aggregation period.
- Minimum (real)           — Minimum value.
- Maximum (real)           — Maximum value.
- Count (real)             — Number of data points.
- UnitName (string)        — Unit (e.g. "Percent", "Bytes", "Count").

Example KQL:
    AzureMetrics
    | where TimeGenerated > ago(1h)
    | where MetricName == "Percentage CPU"
    | summarize AvgCPU=avg(Average) by ResourceId
    | top 5 by AvgCPU desc
"""
