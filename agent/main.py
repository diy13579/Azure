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
    from agent import KustoAgent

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
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # One agent per session (keyed by session_id).  For production use a
    # proper session store (Redis, database, etc.).
    _sessions: dict[str, KustoAgent] = {}

    class ChatRequest(BaseModel):
        message: str
        session_id: str = "default"

    class ChatResponse(BaseModel):
        reply: str
        session_id: str

    class ResetResponse(BaseModel):
        message: str
        session_id: str

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok"}

    @app.post("/chat", response_model=ChatResponse)
    def chat(request: ChatRequest) -> ChatResponse:
        if not request.message.strip():
            raise HTTPException(status_code=400, detail="message must not be empty")

        if request.session_id not in _sessions:
            _sessions[request.session_id] = KustoAgent()

        agent = _sessions[request.session_id]
        try:
            reply = agent.chat(request.message)
        except Exception as exc:  # noqa: BLE001
            logger.error("Error in session %s: %s", request.session_id, exc)
            raise HTTPException(status_code=500, detail=str(exc)) from exc

        return ChatResponse(reply=reply, session_id=request.session_id)

    @app.post("/reset", response_model=ResetResponse)
    def reset(session_id: str = "default") -> ResetResponse:
        if session_id in _sessions:
            _sessions[session_id].reset()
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
