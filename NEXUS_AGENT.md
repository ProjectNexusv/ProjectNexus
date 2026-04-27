# Project Nexus  - Core ADK Architecture

> This document outlines the customized Agent Development Kit (ADK) workflow implemented for Project Nexus.

## The ADK Orchestrator Flow

At the heart of Project Nexus is the **ADK Orchestrator** running within the `brain/` directory. It follows a highly deterministic pipeline designed strictly for proactive execution and continuous learning:

1. **Ingest & Context (Brain + Memory)**

   - The Brain (`brain/adk/`) receives queries from the Telegram channel integration.
   - It cross-references the `memory/` directory to recall previous contexts, successes, and user preferences.
2. **Skill Leveraging (`skills/`)**

   - The Brain browses available modular capabilities in the `skills/` folder.
   - Users can add custom skills to this folder dynamically.
3. **Planning (`action/`)**

   - The ADK parses the query and generates a detailed step-by-step Action Plan script inside the `action/` directory.
   - This script definitively states:
     - What the user query is.
     - What the exact, sequential steps are to achieve it.
     - What specific information we need to ask the user to proceed (if any blockers exist).
4. **Execution & Reaction (`reaction/`)**

   - Based exclusively on the `action/` plan, the system automatically writes production-ready Python or React code into the `reaction/` folder.
   - This code is immediately handed off to local runners (e.g., Celery workers or the terminal).
5. **Finalization (`memory/`)**

   - If the Reaction code successfully solves the user request, the Brain summarizes the outcome and appends the learnings to `memory/`.
   - The workflow loop concludes.
