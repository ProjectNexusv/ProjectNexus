# Development & Engineering Skill

- **Purpose:** Proactive creation of production-ready code (Python, React) in response to User intent.
- **Trigger:** When the Brain is tasked with "build a dashboard", "write a celery task", or "create an endpoint".
- **Operation:**
  1. Determine the necessary architecture (e.g., Next.js for web or FastAPI/Celery for backend).
  2. Proactively write fully implemented, highly-styled, robust code. Do not use generic placeholders. 
  3. Output the generated artifacts directly into the `reaction/` directory.
- **Self-Healing Protocol:**
  - If the generated code throws linting or runtime errors, catch the stack trace, implement the fix, and rewrite the file.
  - Update any operational instructions to reflect the fix so the Brain doesn't make the same syntax error again.
