# The memory/ Directory

- **Purpose:** Long-term context storage and session persistence.
- **Role in ADK:** The ADK checks this directory whenever a new query arrives from Telegram to see if it has resolved similar problems previously. 
- **Post-Execution:** Once a Reaction successfully satisfies the user's intent, the Brain summarizes what it learned and stores it here.
