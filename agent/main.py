"""
Entry point for the Kusto Query Agent.

Two modes:
  1. CLI (default)  — interactive REPL in the terminal.
  2. API server     — FastAPI REST endpoint (run with --api flag).

Usage:
    # Interactive CLI
    python main.py

    # REST API server
    python main.py --api
"""

from __future__ import annotations

import argparse
import logging
import sys
import time

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# CLI REPL
# ---------------------------------------------------------------------------


def run_cli() -> None:
    """Start an interactive REPL session with the Kusto agent."""
    import config
    from agent import KustoAgent

    try:
        config.validate()
    except ValueError as exc:
        print(f"[Configuration Error] {exc}")
        sys.exit(1)

    agent = KustoAgent()

    print("=== Kusto Query Agent ===")
    print("Type your question and press Enter. Type 'exit' or 'quit' to stop.")
    print("Type 'reset' to clear conversation history.\n")

    while True:
        try:
            user_input = input("You: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nGoodbye!")
            sys.exit(0)

        if not user_input:
            continue

        if user_input.lower() in {"exit", "quit"}:
            print("Goodbye!")
            sys.exit(0)

        if user_input.lower() == "reset":
            agent.reset()
            print("Conversation history cleared.\n")
            continue

        try:
            reply = agent.chat(user_input)
            print(f"\nAgent: {reply}\n")
        except Exception as exc:  # noqa: BLE001
            logger.error("Unexpected error: %s", exc)
            print(f"\n[Error] {exc}\n")


# ---------------------------------------------------------------------------
# FastAPI REST API
# ---------------------------------------------------------------------------


def run_api() -> None:
    """Start the FastAPI server."""
    import config

    try:
        config.validate()
    except ValueError as exc:
        print(f"[Configuration Error] {exc}")
        sys.exit(1)

    try:
        import uvicorn
    except ImportError:
        print("uvicorn is not installed. Run: pip install uvicorn")
        sys.exit(1)

    try:
        from fastapi import FastAPI, HTTPException
        from fastapi.middleware.cors import CORSMiddleware
        from pydantic import BaseModel
    except ImportError:
        print("fastapi or pydantic is not installed. Run: pip install fastapi pydantic")
        sys.exit(1)

    from agent import KustoAgent
    import config

    app = FastAPI(
        title="Kusto Query Agent",
        description="AI agent that translates natural language to KQL and returns analyzed results.",
        version="1.0.0",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=config.API_CORS_ORIGINS,
        allow_methods=["POST", "GET"],
        allow_headers=["Content-Type", "Authorization"],
    )

    # Session store: maps session_id → (KustoAgent, last_access_timestamp)
    # Sessions idle for more than SESSION_TTL_SECONDS are evicted.
    SESSION_TTL_SECONDS = 3600  # 1 hour
    MAX_SESSIONS = 500
    _sessions: dict[str, tuple[KustoAgent, float]] = {}

    class ChatRequest(BaseModel):
        message: str
        session_id: str = "default"

    class ChatResponse(BaseModel):
        reply: str
        session_id: str

    class ResetResponse(BaseModel):
        message: str
        session_id: str

    def _get_or_create_session(session_id: str) -> KustoAgent:
        """Return existing agent for session_id, or create a new one.

        Evicts idle sessions (TTL exceeded) and enforces MAX_SESSIONS limit.
        """
        now = time.monotonic()

        # Evict expired sessions
        expired = [sid for sid, (_, ts) in _sessions.items() if now - ts > SESSION_TTL_SECONDS]
        for sid in expired:
            del _sessions[sid]

        if session_id in _sessions:
            agent, _ = _sessions[session_id]
            _sessions[session_id] = (agent, now)
            return agent

        if len(_sessions) >= MAX_SESSIONS:
            # Evict the least-recently-used session
            lru_sid = min(_sessions, key=lambda s: _sessions[s][1])
            del _sessions[lru_sid]
            logger.warning("Session limit reached; evicted session %s", lru_sid)

        agent = KustoAgent()
        _sessions[session_id] = (agent, now)
        return agent

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok"}

    @app.post("/chat", response_model=ChatResponse)
    def chat(request: ChatRequest) -> ChatResponse:
        if not request.message.strip():
            raise HTTPException(status_code=400, detail="message must not be empty")

        agent = _get_or_create_session(request.session_id)
        try:
            reply = agent.chat(request.message)
        except Exception as exc:  # noqa: BLE001
            logger.error("Error in session %s: %s", request.session_id, exc)
            raise HTTPException(status_code=500, detail=str(exc)) from exc

        return ChatResponse(reply=reply, session_id=request.session_id)

    @app.post("/reset", response_model=ResetResponse)
    def reset(session_id: str = "default") -> ResetResponse:
        if session_id in _sessions:
            agent, ts = _sessions[session_id]
            agent.reset()
            _sessions[session_id] = (agent, ts)
        return ResetResponse(message="Conversation history cleared.", session_id=session_id)

    uvicorn.run(app, host=config.API_HOST, port=config.API_PORT)


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Kusto Query Agent")
    parser.add_argument(
        "--api",
        action="store_true",
        help="Run as a FastAPI REST API server instead of the interactive CLI.",
    )
    args = parser.parse_args()

    if args.api:
        run_api()
    else:
        run_cli()
