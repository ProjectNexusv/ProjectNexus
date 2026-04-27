"""
Project Nexus — Celery Worker for Async Code Execution

Decouples heavy code execution from the main agent thread by offloading
subprocess runs to a Redis-backed Celery worker pool.

Prerequisites:
    Redis running on localhost:6379 (or set CELERY_BROKER_URL in .env)

Start worker:
    celery -A brain.adk.celery_worker worker --loglevel=info --concurrency=4

Env vars:
    CELERY_BROKER_URL   — Redis URL (default: redis://localhost:6379/0)
    CELERY_RESULT_BACKEND — Redis URL for results (default: same as broker)
"""

import os
import sys
import subprocess
import datetime

from dotenv import load_dotenv
from celery import Celery

_project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
load_dotenv(os.path.join(_project_root, '.env'))

BROKER_URL = os.environ.get("CELERY_BROKER_URL", "redis://localhost:6379/0")
RESULT_BACKEND = os.environ.get("CELERY_RESULT_BACKEND", BROKER_URL)

celery_app = Celery(
    "nexus_worker",
    broker=BROKER_URL,
    backend=RESULT_BACKEND,
)

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    task_time_limit=120,       # Hard kill after 2 minutes
    task_soft_time_limit=90,   # Soft limit (raises SoftTimeLimitExceeded)
    worker_max_tasks_per_child=50,  # Recycle workers to prevent memory leaks
)


@celery_app.task(bind=True, name="nexus.execute_reaction_file")
def execute_reaction_file(self, filename: str) -> dict:
    """Execute a file from the reaction/ directory in a subprocess.

    This is the async-safe version of run_reaction_file. Instead of blocking
    the main agent thread, the Telegram listener or orchestrator dispatches
    this task to a Celery worker.

    Args:
        filename: The filename to run (e.g. 'data_processor.py').

    Returns:
        dict: status, stdout, stderr, return_code, and execution metadata.
    """
    reaction_dir = os.path.join(_project_root, 'reaction')
    filepath = os.path.join(reaction_dir, filename)

    if not os.path.exists(filepath):
        return {"status": "error", "message": f"File not found: {filepath}"}

    if filename.endswith('.py'):
        cmd = [sys.executable, filepath]
    elif filename.endswith('.js'):
        cmd = ['node', filepath]
    else:
        return {"status": "error", "message": f"Unsupported file type: {filename}"}

    started_at = datetime.datetime.utcnow().isoformat()

    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=90,
            cwd=reaction_dir,
        )
        return {
            "status": "success" if result.returncode == 0 else "error",
            "stdout": result.stdout[:4000],
            "stderr": result.stderr[:4000],
            "return_code": result.returncode,
            "filename": filename,
            "started_at": started_at,
            "task_id": self.request.id,
        }
    except subprocess.TimeoutExpired:
        return {
            "status": "error",
            "message": "Execution timed out after 90 seconds",
            "filename": filename,
            "started_at": started_at,
            "task_id": self.request.id,
        }


@celery_app.task(bind=True, name="nexus.run_agent_pipeline")
def run_agent_pipeline(self, user_id: str, message_text: str) -> dict:
    """Run the full Nexus agent pipeline as a background task.

    Used when the Telegram listener wants to offload the entire agent
    execution to a worker (for long-running requests).

    Args:
        user_id: The Telegram user ID.
        message_text: The user's message text.

    Returns:
        dict: The agent's final response text and metadata.
    """
    import asyncio
    sys.path.insert(0, os.path.dirname(__file__))

    # Late import to avoid circular dependency during worker startup
    from agent import root_agent
    from google.adk.runners import InMemoryRunner
    from google.adk.sessions import InMemorySessionService
    from google.genai import types

    async def _run():
        session_service = InMemorySessionService()
        runner = InMemoryRunner(agent=root_agent, app_name="nexus_oss")

        session = await session_service.create_session(
            app_name="nexus_oss",
            user_id=user_id,
        )

        user_message = types.Content(
            role="user",
            parts=[types.Part.from_text(text=message_text)],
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

        return final_response

    response = asyncio.run(_run())

    return {
        "status": "success",
        "response": response or "Processing complete.",
        "user_id": user_id,
        "task_id": self.request.id,
    }
