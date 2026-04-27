# Telegram & Dispatch Routing

This folder contains the "Brain" layer of the system.
The Brain is responsible for parsing inputs (often connected to Telegram bots or API endpoints) and matching natural language to the deterministic `action/` skills, deciding what `reaction/` files to produce or execute.

Future dispatcher code, routing tables, and queue handlers (like Celery configurations) should dwell here.
