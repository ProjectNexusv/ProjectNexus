# Project Nexus

**Multi-agent orchestration system built on [Google ADK](https://google.github.io/adk-docs/).** Gemini and Claude collaborate to turn natural language requests into working code through an autonomous Action → Reaction → Execution pipeline with self-healing capabilities.

![Architecture](architecture.png)

---

## Architecture

```
User Request → Coordinator (Gemini 2.5 Flash)
                   ↓ transfer_to_agent
              SequentialAgent
                   ├── Brain (Claude Sonnet 4) → action plan + memory + skills
                   ├── Reaction Engine (Claude Sonnet 4) → write code to disk
                   └── Self-Healing Loop (LoopAgent, 3 iterations)
                       ├── Execution Engine (Gemini) → run code, capture stderr
                       └── Code Healer (Claude) → read errors, rewrite fixes
```

| Agent                      | Model            | Role                                    | Tools                                              |
| -------------------------- | ---------------- | --------------------------------------- | -------------------------------------------------- |
| **Coordinator**      | Gemini 2.5 Flash | Routes requests to the pipeline         | `transfer_to_agent` (auto)                       |
| **Brain**            | Claude Sonnet 4  | Analyzes requests, creates action plans | `save_memory`, `load_memory`, `list_skills`  |
| **Reaction Engine**  | Claude Sonnet 4  | Generates production code from plans    | `write_reaction_file`                            |
| **Execution Engine** | Gemini 2.5 Flash | Runs generated code in subprocess       | `run_reaction_file` (with `ToolContext` state) |
| **Code Healer**      | Claude Sonnet 4  | Reads stderr, fixes broken code         | `read_reaction_file`, `write_reaction_file`    |

**Model specialization:** Claude handles reasoning-intensive tasks (planning, code generation, debugging). Gemini handles fast routing and tool execution natively within ADK.

---

## Setup

### Prerequisites

- Python 3.10+
- Redis (for Celery async execution)
- [Google API Key](https://aistudio.google.com/app/apikey)
- [Anthropic API Key](https://console.anthropic.com/settings/keys)

### Install

```bash
git clone https://github.com/your-org/ProjectNexus.git
cd ProjectNexus
python3 -m venv .venv
source .venv/bin/activate
pip install -r brain/adk/requirements.txt
```

### Configure

```bash
cp .env.example .env
# Add your API keys to .env
```

---

## Usage

### ADK CLI

```bash
# Interactive terminal
adk run brain/adk

# Web UI at http://localhost:8000
adk web brain/adk
```

### Programmatic Runner

```bash
# Single query
python3 brain/adk/orchestrator.py "Create a Python script that fetches weather data"

# Interactive REPL
python3 brain/adk/orchestrator.py
```

### Telegram Webhook

```bash
# Start the webhook listener
uvicorn brain.adk.telegram_listener:app --host 0.0.0.0 --port 8443

# Set up webhook (replace with your public URL)
curl -X POST http://localhost:8443/setup-webhook \
  -H "Content-Type: application/json" \
  -d '{"url": "https://your-domain.com/webhook"}'
```

### Celery Workers

```bash
# Start Redis
redis-server

# Start Celery worker pool
celery -A brain.adk.celery_worker worker --loglevel=info --concurrency=4
```

---

## Project Structure

```
ProjectNexus/
├── brain/
│   └── adk/
│       ├── agent.py              # Agent definitions and tools (root_agent export)
│       ├── orchestrator.py       # CLI runner (InMemoryRunner)
│       ├── telegram_listener.py  # FastAPI webhook server
│       ├── celery_worker.py      # Redis-backed async task queue
│       └── requirements.txt
├── reaction/                     # Generated code output directory
├── memory/                       # Persistent session logs
├── skills/                       # User-extensible skill definitions (.md)
├── action/                       # Action plan artifacts
├── identity/                     # Agent identity configuration
├── .env.example                  # Environment variable template
└── .env                          # Your API keys (git-ignored)
```

---

## Skills

Skills are markdown files in `skills/` that define capabilities the Brain agent can reference during planning. The skills loader reads all `.md` files and injects them into the Brain's instruction context.

To add a new skill, create a `.md` file in `skills/`:

```markdown
# API Integration Skill

- **Purpose:** Connect to external APIs for data retrieval.
- **Trigger:** When the Brain needs live data from a REST endpoint.
- **Operation:**
  2. Handle authentication, rate limiting, and error responses.
  3. Parse the response and structure data for downstream use.
```

### Implicit Tool Loading (Inspired by PraisonAI)

In addition to Markdown skill plans, you can write **Native Python Definitions**. Simply drop any Python function into `skills/custom_tools.py` with type hints and a docstring. The `nexus_brain` will dynamically ingest these functions as native ADK Tools, allowing it to execute code logic natively while formulating action plans.

```python
# inside skills/custom_tools.py
def get_crypto_price(ticker: str) -> float:
    """Fetches the real-time price of a cryptocurrency.
    Args:
        ticker: The crypto symbol (e.g. BTC)
    """
    # Logic goes here
    return 65000.00
```
This removes integration overhead, letting you radically extend the Brain's capabilities with pure Python.

---

## Self-Healing Loop

The Execution Engine captures stdout/stderr via `ToolContext` session state. When code fails:

1. **Execution Engine** runs the file, stores `stderr` in session state
2. **Code Healer** reads the error, reads the broken source file
3. **Code Healer** rewrites the file with fixes
4. Loop repeats (up to 3 iterations) until the code passes

---

## License

Apache 2.0
