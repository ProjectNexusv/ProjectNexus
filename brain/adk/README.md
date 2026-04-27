# Agent Development Kit (ADK) Orchestrator

This directory houses the foundational ADK. It acts as the "Main Brain" and orchestrates the entire flow:

1. Listens to the Telegram channel queries.
2. Checks `../memory/` for historical context.
3. Leverages capabilities listed in `../skills/`.
4. Writes a definitive playbook to `../action/`.
5. Prompts the generation of scripts in `../reaction/`.
6. Triggers background tasks via Celery.
7. Commits the results back to `../memory/`.
