# Browser & Research Skill

- **Purpose:** Outbound environment research and web UI interaction.
- **Trigger:** When the Brain identifies a user request such as "search for X", "read the docs on Y", or "find out what Z is doing".
- **Operation:**
  1. Leverage the built-in browser automation tools to load up URLs.
  2. Inspect the DOM, navigate UI elements, and capture text or screenshots.
  3. Extract exactly what is required and structure it for the Brain.
- **Self-Healing Protocol:**
  - If a website returns a 403 or blocks the agent, the skill dictates falling back to search engine APIs (like SERP API) if configured.
  - If all avenues fail, clearly halt and ask the user for a new URL or manual intervention.
