"""
Agent orchestration: LLM + Kusto tool loop.

Uses the Azure OpenAI chat-completions API with function calling.
Supports multi-turn conversations and automatic KQL error-retry.
"""

from __future__ import annotations

import json
import logging
from typing import Iterator

from openai import AzureOpenAI

import config
from kusto_tool import KUSTO_TOOL_SCHEMA, dispatch_tool_call
from schema_docs import SCHEMA_DOCS

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# System prompt
# ---------------------------------------------------------------------------

SYSTEM_PROMPT = f"""You are a data analyst assistant that helps users query and understand data \
stored in Azure Data Explorer (Kusto).

## Your capabilities
- You can run Kusto Query Language (KQL) queries by calling the `run_kusto_query` tool.
- You translate the user's natural-language questions into valid KQL.
- After receiving query results you interpret them and provide a clear, concise answer.

## Guidelines
1. Always call `run_kusto_query` to retrieve real data before answering data questions.
2. Write KQL that is as specific as possible — filter by time range and relevant columns.
3. If a query fails, examine the error, fix the KQL, and retry (up to {config.MAX_QUERY_RETRIES} times).
4. Present results in a human-readable format: use bullet points, tables, or prose as appropriate.
5. If results are truncated (more than {config.MAX_RESULT_ROWS} rows), mention it in your answer.
6. Never guess data values; always base answers on actual query results.
7. If the user asks something unrelated to the available data, politely explain you can only \
query the listed tables.

## Available schema
{SCHEMA_DOCS}
"""


# ---------------------------------------------------------------------------
# Agent class
# ---------------------------------------------------------------------------


class KustoAgent:
    """Stateful agent that maintains conversation history."""

    def __init__(self) -> None:
        # Build the Azure OpenAI client
        kwargs: dict = {
            "azure_endpoint": config.AZURE_OPENAI_ENDPOINT,
            "api_version": config.AZURE_OPENAI_API_VERSION,
        }
        if config.AZURE_OPENAI_API_KEY:
            kwargs["api_key"] = config.AZURE_OPENAI_API_KEY
        else:
            # Use DefaultAzureCredential token for Managed Identity / az login
            from azure.identity import DefaultAzureCredential, get_bearer_token_provider

            credential = DefaultAzureCredential()
            kwargs["azure_ad_token_provider"] = get_bearer_token_provider(
                credential, "https://cognitiveservices.azure.com/.default"
            )

        self._client = AzureOpenAI(**kwargs)
        self._messages: list[dict] = [{"role": "system", "content": SYSTEM_PROMPT}]

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def chat(self, user_input: str) -> str:
        """Send *user_input*, run the tool loop, return the final assistant reply."""
        self._append_user(user_input)
        return self._run_loop()

    def chat_stream(self, user_input: str) -> Iterator[str]:
        """Streaming variant — yields text chunks as they arrive.

        Note: tool calls are processed synchronously before streaming the
        final answer, so the stream only covers the last assistant turn.
        """
        self._append_user(user_input)
        # Run tool calls non-streaming, then stream the final answer
        final_reply = self._run_loop(stream=False)
        # Yield the final reply word-by-word to simulate streaming
        for word in final_reply.split(" "):
            yield word + " "

    def reset(self) -> None:
        """Clear conversation history (keep system prompt)."""
        self._messages = [self._messages[0]]

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _append_user(self, content: str) -> None:
        self._messages.append({"role": "user", "content": content})
        self._trim_history()

    def _trim_history(self) -> None:
        """Keep the system prompt + last MAX_CONVERSATION_TURNS user/assistant pairs."""
        max_msgs = 1 + config.MAX_CONVERSATION_TURNS * 2
        if len(self._messages) > max_msgs:
            self._messages = [self._messages[0]] + self._messages[-(max_msgs - 1):]

    def _run_loop(self, stream: bool = False) -> str:
        """Agentic loop: call LLM → execute tools → repeat until done."""
        retries_left = config.MAX_QUERY_RETRIES

        while True:
            response = self._client.chat.completions.create(
                model=config.AZURE_OPENAI_DEPLOYMENT,
                messages=self._messages,
                tools=[KUSTO_TOOL_SCHEMA],
                tool_choice="auto",
            )

            message = response.choices[0].message

            # Append raw assistant message (may contain tool_calls)
            self._messages.append(message.model_dump(exclude_none=True))

            # If no tool calls → final answer
            if not message.tool_calls:
                return message.content or ""

            # Process each tool call
            any_error = False
            for tool_call in message.tool_calls:
                logger.info("Tool call: %s(%s)", tool_call.function.name, tool_call.function.arguments)
                result_json = dispatch_tool_call(
                    tool_call.function.name,
                    tool_call.function.arguments,
                )
                result = json.loads(result_json)
                if result.get("error"):
                    any_error = True

                self._messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": tool_call.id,
                        "content": result_json,
                    }
                )

            # If all tool calls had errors, count a retry
            if any_error:
                if retries_left <= 0:
                    # Let the LLM compose an error response
                    logger.warning("Max query retries reached; letting LLM handle the error.")
                else:
                    retries_left -= 1
                    logger.info("Query error — retrying (%d retries left).", retries_left)
