"""
Project Nexus — Programmatic ADK Runner

Standalone runner for the Nexus agent pipeline using InMemoryRunner.
Use this for CLI execution, programmatic calls, or as the entrypoint
for Telegram webhook integration.

Usage:
    python3 brain/adk/orchestrator.py "Your request here"
    python3 brain/adk/orchestrator.py  (interactive mode)
"""

import os
import sys
import asyncio

from dotenv import load_dotenv
_project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
load_dotenv(os.path.join(_project_root, '.env'))

sys.path.insert(0, os.path.dirname(__file__))
from agent import root_agent

from google.adk.runners import InMemoryRunner
from google.genai import types


APP_NAME = "nexus_oss"
USER_ID = "nexus_user"


async def run_query(user_request: str) -> str:
    """Execute a user request through the full Nexus ADK pipeline.

    Args:
        user_request: Natural language request from the user.

    Returns:
        The final agent response text.
    """
    runner = InMemoryRunner(agent=root_agent, app_name=APP_NAME)

    session = await runner.session_service.create_session(
        app_name=APP_NAME,
        user_id=USER_ID,
    )

    user_message = types.Content(
        role="user",
        parts=[types.Part.from_text(text=user_request)],
    )

    final_response = ""
    async for event in runner.run_async(
        user_id=USER_ID,
        session_id=session.id,
        new_message=user_message,
    ):
        if event.content and event.content.parts:
            for part in event.content.parts:
                if part.text:
                    print(f"[{event.author}] {part.text}")
                    if event.author != USER_ID:
                        final_response = part.text

    return final_response


async def interactive_mode():
    """Run the agent in interactive REPL mode."""
    print("=" * 60)
    print("  Project Nexus — Interactive Agent")
    print("  Type 'quit' to exit")
    print("=" * 60)

    runner = InMemoryRunner(agent=root_agent, app_name=APP_NAME)

    session = await runner.session_service.create_session(
        app_name=APP_NAME,
        user_id=USER_ID,
    )

    while True:
        try:
            user_input = input("\nYou > ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nExiting.")
            break

        if user_input.lower() in ('quit', 'exit', 'q'):
            print("Exiting.")
            break

        if not user_input:
            continue

        user_message = types.Content(
            role="user",
            parts=[types.Part.from_text(text=user_input)],
        )

        print("\nAgent > ", end="", flush=True)
        async for event in runner.run_async(
            user_id=USER_ID,
            session_id=session.id,
            new_message=user_message,
        ):
            if event.is_final_response():
                if event.content and event.content.parts:
                    for part in event.content.parts:
                        if part.text:
                            print(part.text)
                break


async def handle_telegram_query(user_request: str, user_id: str = USER_ID) -> str:
    """Entrypoint for Telegram webhook / external service integration.

    Args:
        user_request: The message text from the external service.
        user_id: Unique user identifier for session tracking.

    Returns:
        The agent's response text.
    """
    runner = InMemoryRunner(agent=root_agent, app_name=APP_NAME)

    session = await runner.session_service.create_session(
        app_name=APP_NAME,
        user_id=user_id,
    )

    user_message = types.Content(
        role="user",
        parts=[types.Part.from_text(text=user_request)],
    )

    final_response = ""
    async for event in runner.run_async(
        user_id=user_id,
        session_id=session.id,
        new_message=user_message,
    ):
        if event.is_final_response():
            if event.content and event.content.parts:
                final_response = event.content.parts[0].text
            break

    return final_response or "Processing complete."


if __name__ == "__main__":
    if len(sys.argv) > 1:
        query = " ".join(sys.argv[1:])
        print(f"Running query: {query}\n")
        result = asyncio.run(run_query(query))
        print(f"\nFinal result: {result}")
    else:
        asyncio.run(interactive_mode())
