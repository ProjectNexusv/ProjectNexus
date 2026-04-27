# The reaction/ Directory

- **Purpose:** The output sandbox for generated code.
- **Role in ADK:** Using the explicit instructions mapped out in the `action/` plan, the Brain automatically writes fully working React snippets or Python scripts directly to this folder.
- **Execution:** These files are built to be picked up proactively by a background process like Celery or simply run via terminal commands to solve the user's request securely.
