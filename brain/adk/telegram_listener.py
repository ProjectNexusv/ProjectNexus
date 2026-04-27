"""
Project Nexus — Telegram Webhook Listener

FastAPI server that receives Telegram Bot API webhook updates and routes
user messages through the Nexus ADK Coordinator agent pipeline.

Start:
    uvicorn brain.adk.telegram_listener:app --host 0.0.0.0 --port 8443

For development with ngrok:
    ngrok http 8443
    Then set webhook: https://<ngrok-url>/webhook

Env vars:
    TELEGRAM_BOT_TOKEN  — Your Telegram bot token from @BotFather
    GOOGLE_API_KEY      — For Gemini agents
    ANTHROPIC_API_KEY   — For Claude agents
"""

import os
import sys
import asyncio
import logging

from dotenv import load_dotenv
from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse
import uvicorn

_project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
load_dotenv(os.path.join(_project_root, '.env'))

TELEGRAM_BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN")
if not TELEGRAM_BOT_TOKEN:
    print("FATAL: TELEGRAM_BOT_TOKEN is not set in .env", file=sys.stderr)
    sys.exit(1)

# Import agent and runner after env is loaded
sys.path.insert(0, os.path.dirname(__file__))
from agent import root_agent

from google.adk.runners import InMemoryRunner
from google.adk.sessions import InMemorySessionService
from google.genai import types

import httpx

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("nexus.telegram")

# =============================================================================
# ADK Runner (shared across requests)
# =============================================================================

APP_NAME = "nexus_oss"
session_service = InMemorySessionService()
runner = InMemoryRunner(agent=root_agent, app_name=APP_NAME)

# Track sessions per Telegram user
_user_sessions: dict[str, str] = {}


async def _get_or_create_session(telegram_user_id: str) -> str:
    """Get existing session ID or create a new one for a Telegram user."""
    if telegram_user_id in _user_sessions:
        return _user_sessions[telegram_user_id]

    session = await session_service.create_session(
        app_name=APP_NAME,
        user_id=telegram_user_id,
    )
    _user_sessions[telegram_user_id] = session.id
    return session.id


async def run_agent_for_user(telegram_user_id: str, message_text: str) -> str:
    """Run the Nexus agent pipeline for a Telegram user message."""
    session_id = await _get_or_create_session(telegram_user_id)

    user_message = types.Content(
        role="user",
        parts=[types.Part.from_text(text=message_text)],
    )

    final_response = ""
    async for event in runner.run_async(
        user_id=telegram_user_id,
        session_id=session_id,
        new_message=user_message,
    ):
        if event.is_final_response():
            if event.content and event.content.parts:
                final_response = event.content.parts[0].text
            break

    return final_response or "Processing complete. No text response generated."


# =============================================================================
# Telegram API helpers
# =============================================================================

TELEGRAM_API = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}"


async def send_telegram_message(chat_id: int, text: str):
    """Send a message back to Telegram."""
    # Telegram has a 4096 char limit per message
    chunks = [text[i:i+4000] for i in range(0, len(text), 4000)]
    async with httpx.AsyncClient(timeout=30) as client:
        for chunk in chunks:
            await client.post(
                f"{TELEGRAM_API}/sendMessage",
                json={"chat_id": chat_id, "text": chunk, "parse_mode": "Markdown"},
            )


async def send_typing_action(chat_id: int):
    """Show 'typing...' indicator in Telegram."""
    async with httpx.AsyncClient(timeout=10) as client:
        await client.post(
            f"{TELEGRAM_API}/sendChatAction",
            json={"chat_id": chat_id, "action": "typing"},
        )


# =============================================================================
# FastAPI App
# =============================================================================

app = FastAPI(title="Project Nexus Telegram Listener")


@app.post("/webhook")
async def telegram_webhook(request: Request):
    """Receive Telegram webhook updates and process them through the Nexus pipeline."""
    data = await request.json()

    message = data.get("message")
    if not message:
        return JSONResponse({"ok": True, "note": "no message"})

    text = message.get("text", "")
    if not text:
        return JSONResponse({"ok": True, "note": "no text"})

    chat_id = message["chat"]["id"]
    user_id = str(message["from"]["id"])
    username = message["from"].get("username", "unknown")

    logger.info(f"Message from @{username} (user_id={user_id}): {text[:100]}")

    # Send typing indicator
    await send_typing_action(chat_id)

    # Run agent pipeline
    try:
        response = await run_agent_for_user(user_id, text)
        await send_telegram_message(chat_id, response)
    except Exception as e:
        logger.error(f"Agent error for user {user_id}: {e}", exc_info=True)
        await send_telegram_message(chat_id, f"⚠️ Error processing your request: {str(e)[:500]}")

    return JSONResponse({"ok": True})


@app.get("/health")
async def health():
    """Health check endpoint."""
    return {"status": "ok", "agent": root_agent.name, "model": str(root_agent.model)}


@app.post("/setup-webhook")
async def setup_webhook(request: Request):
    """Set the Telegram webhook URL. POST with JSON: {"url": "https://your-domain/webhook"}"""
    data = await request.json()
    webhook_url = data.get("url")
    if not webhook_url:
        return JSONResponse({"error": "url field required"}, status_code=400)

    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.post(
            f"{TELEGRAM_API}/setWebhook",
            json={"url": webhook_url},
        )
        return JSONResponse(resp.json())


if __name__ == "__main__":
    uvicorn.run(
        "telegram_listener:app",
        host="0.0.0.0",
        port=8443,
        reload=False,
    )
