"""
Project Nexus — ADK Agent Definition (Production)

3-Layer Architecture:
  Layer 1: Directive/Action  → action plans saved as .md in action/
  Layer 2: Orchestration     → Coordinator routes, Brain plans, agents collaborate
  Layer 3: Execution/Reaction → deterministic code generated in reaction/

Agent Tree:
  Coordinator (Gemini)
    └── action_reaction_pipeline (SequentialAgent)
        ├── nexus_brain (Claude) → writes action plan .md + loads identity/skills/memory
        ├── reaction_engine (Claude) → generates code from the action plan
        └── self_healing_loop (LoopAgent, max_iterations=3)
            ├── execution_engine (Gemini) → runs code, captures stderr via ToolContext
            └── code_healer (Claude) → reads stderr + source, rewrites fixes

Required env vars in .env:
  GOOGLE_API_KEY       — Gemini (Coordinator, Execution)
  ANTHROPIC_API_KEY    — Claude via LiteLlm (Brain, Reaction, Healer)
"""

import os
import sys
import subprocess
import glob
import datetime

from dotenv import load_dotenv

_project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
load_dotenv(os.path.join(_project_root, '.env'))

_google_key = os.environ.get("GOOGLE_API_KEY")
_anthropic_key = os.environ.get("ANTHROPIC_API_KEY")

if not _google_key:
    print("FATAL: GOOGLE_API_KEY is not set in .env", file=sys.stderr)
    sys.exit(1)

if not _anthropic_key:
    print("FATAL: ANTHROPIC_API_KEY is not set in .env", file=sys.stderr)
    sys.exit(1)

from google.adk.agents import Agent, SequentialAgent, LoopAgent
from google.adk.models.lite_llm import LiteLlm
from google.adk.tools.tool_context import ToolContext

GEMINI = 'gemini-2.5-flash'


# =============================================================================
# 1. CONTEXT LOADERS — Identity, Skills, Memory read at startup
# =============================================================================

def _read_file_safe(path: str) -> str:
    """Read a file and return its content, or empty string if missing."""
    if os.path.exists(path):
        with open(path, 'r') as f:
            return f.read()
    return ""


def _load_identity() -> str:
    """Load SOUL.md, IDENTITY.md, and ORCHESTRATION.md from identity/ directory."""
    soul = _read_file_safe(os.path.join(_project_root, 'identity', 'SOUL.md'))
    identity = _read_file_safe(os.path.join(_project_root, 'identity', 'IDENTITY.md'))
    orchestration = _read_file_safe(os.path.join(_project_root, 'identity', 'ORCHESTRATION.md'))
    parts = []
    if soul:
        parts.append(soul)
    if identity:
        parts.append(identity)
    if orchestration:
        parts.append(orchestration)
    return "\n\n".join(parts)


def _load_skills_context() -> str:
    """Read all .md files from skills/ directory."""
    skills_dir = os.path.join(_project_root, 'skills')
    if not os.path.isdir(skills_dir):
        return ""
    skill_files = glob.glob(os.path.join(skills_dir, '*.md'))
    parts = []
    for sf in sorted(skill_files):
        name = os.path.basename(sf)
        if name.lower() == 'readme.md':
            continue
        with open(sf, 'r') as f:
            parts.append(f"=== SKILL: {name} ===\n{f.read()}")
    return "\n\n".join(parts)


IDENTITY_CONTEXT = _load_identity()
SKILLS_CONTEXT = _load_skills_context()


# =============================================================================
# 2. TOOLS — Deterministic Python functions the agents can call
# =============================================================================

def save_memory(context_data: str) -> dict:
    """Saves contextual memory to build persistent knowledge.

    Args:
        context_data: The text content to append to the memory log.

    Returns:
        dict: status of the operation.
    """
    memory_dir = os.path.join(_project_root, 'memory')
    os.makedirs(memory_dir, exist_ok=True)
    ts = datetime.datetime.now().isoformat()
    memory_file = os.path.join(memory_dir, 'session_log.txt')
    with open(memory_file, 'a') as f:
        f.write(f"[{ts}] {context_data}\n---\n")
    return {"status": "success", "file": memory_file}


def load_memory() -> dict:
    """Reads the accumulated memory log for prior context.

    Returns:
        dict: status and the memory content (last 4000 chars).
    """
    memory_file = os.path.join(_project_root, 'memory', 'session_log.txt')
    if not os.path.exists(memory_file):
        return {"status": "success", "content": "(no prior memory)"}
    with open(memory_file, 'r') as f:
        content = f.read()
    return {"status": "success", "content": content[-4000:]}


def save_action_plan(plan_content: str, plan_name: str) -> dict:
    """Saves the action plan as a .md file in the action/ directory.

    This is the directive layer — the Brain writes structured plans here
    so the Reaction Engine knows exactly what to build.

    Args:
        plan_content: The full markdown content of the action plan.
        plan_name: A short descriptive name (e.g. 'weather_api_fetcher').

    Returns:
        dict: status and the file path of the saved plan.
    """
    action_dir = os.path.join(_project_root, 'action')
    os.makedirs(action_dir, exist_ok=True)
    # Sanitize filename
    safe_name = "".join(c if c.isalnum() or c in ('_', '-') else '_' for c in plan_name)
    filename = f"{safe_name}.md"
    filepath = os.path.join(action_dir, filename)
    with open(filepath, 'w') as f:
        f.write(plan_content)
    return {"status": "success", "file": filepath, "filename": filename}


def read_action_plan(plan_name: str) -> dict:
    """Reads an action plan .md file from the action/ directory.

    Args:
        plan_name: The name of the plan file (with or without .md extension).

    Returns:
        dict: status and the plan content.
    """
    action_dir = os.path.join(_project_root, 'action')
    if not plan_name.endswith('.md'):
        plan_name = f"{plan_name}.md"
    filepath = os.path.join(action_dir, plan_name)
    if not os.path.exists(filepath):
        # Try listing available plans
        available = [f for f in os.listdir(action_dir) if f.endswith('.md') and f != 'README.md'] if os.path.isdir(action_dir) else []
        return {"status": "error", "message": f"Plan not found: {plan_name}", "available_plans": available}
    with open(filepath, 'r') as f:
        content = f.read()
    return {"status": "success", "filename": plan_name, "content": content}


def list_skills() -> dict:
    """Returns the list of available skills from the skills/ directory.

    Returns:
        dict: status and list of skill names with descriptions.
    """
    skills_dir = os.path.join(_project_root, 'skills')
    if not os.path.isdir(skills_dir):
        return {"status": "success", "skills": []}
    skill_files = glob.glob(os.path.join(skills_dir, '*.md'))
    skills = []
    for sf in sorted(skill_files):
        name = os.path.basename(sf)
        if name.lower() == 'readme.md':
            continue
        with open(sf, 'r') as f:
            first_line = f.readline().strip().lstrip('# ')
        skills.append({"file": name, "title": first_line})
    return {"status": "success", "skills": skills}


def write_reaction_file(code_content: str, filename: str) -> dict:
    """Writes generated code to the reaction/ directory.

    Args:
        code_content: The full source code to write.
        filename: Target filename (e.g. 'weather_fetcher.py').

    Returns:
        dict: status and absolute path of the created file.
    """
    reaction_dir = os.path.join(_project_root, 'reaction')
    os.makedirs(reaction_dir, exist_ok=True)
    filepath = os.path.join(reaction_dir, filename)
    with open(filepath, 'w') as f:
        f.write(code_content)
    return {"status": "success", "file": filepath}


def run_reaction_file(filename: str, tool_context: ToolContext) -> dict:
    """Executes a file from reaction/ and stores stderr in session state.

    Args:
        filename: The filename to run (e.g. 'weather_fetcher.py').
        tool_context: ADK ToolContext for session state access.

    Returns:
        dict: status, stdout, stderr, and return_code.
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

    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=60,
            cwd=reaction_dir,
        )
        tool_context.state["last_execution_filename"] = filename
        tool_context.state["last_execution_stdout"] = result.stdout[:2000]
        tool_context.state["last_execution_stderr"] = result.stderr[:2000]
        tool_context.state["last_execution_returncode"] = result.returncode
        tool_context.state["execution_passed"] = (result.returncode == 0)

        return {
            "status": "success" if result.returncode == 0 else "error",
            "stdout": result.stdout,
            "stderr": result.stderr,
            "return_code": result.returncode,
        }
    except subprocess.TimeoutExpired:
        tool_context.state["last_execution_stderr"] = "TIMEOUT: exceeded 60 seconds"
        tool_context.state["execution_passed"] = False
        return {"status": "error", "message": "Execution timed out after 60 seconds"}


def read_reaction_file(filename: str) -> dict:
    """Reads a file from reaction/ so the healer can see the current code.

    Args:
        filename: The filename to read.

    Returns:
        dict: status and file contents.
    """
    reaction_dir = os.path.join(_project_root, 'reaction')
    filepath = os.path.join(reaction_dir, filename)
    if not os.path.exists(filepath):
        return {"status": "error", "message": f"File not found: {filepath}"}
    with open(filepath, 'r') as f:
        content = f.read()
    return {"status": "success", "filename": filename, "content": content}


def _load_custom_tools() -> list:
    """Dynamically load top-level functions from skills/custom_tools.py as tools (PraisonAI style)."""
    import importlib.util
    import inspect
    import sys
    
    custom_tools_path = os.path.join(_project_root, 'skills', 'custom_tools.py')
    if not os.path.exists(custom_tools_path):
        return []

    try:
        spec = importlib.util.spec_from_file_location("custom_tools", custom_tools_path)
        module = importlib.util.module_from_spec(spec)
        sys.modules["custom_tools"] = module
        spec.loader.exec_module(module)

        tools = []
        for name, obj in inspect.getmembers(module):
            # Only binding functions defined directly in custom_tools.py
            if inspect.isfunction(obj) and not name.startswith('_'):
                if obj.__module__ == "custom_tools":
                    tools.append(obj)
        return tools
    except Exception as e:
        print(f"Warning: Failed to load custom tools: {e}")
        return []

custom_dynamic_tools = _load_custom_tools()


# =============================================================================
# 3. AGENT DEFINITIONS — Identity + Skills injected into instructions
# =============================================================================

# Build the Brain's full instruction with identity + skills context
_brain_instruction = (
    "You are the Brain of Project Nexus — the central planning intelligence.\n\n"
)

if IDENTITY_CONTEXT:
    _brain_instruction += (
        "=== YOUR IDENTITY ===\n"
        f"{IDENTITY_CONTEXT}\n\n"
    )

_brain_instruction += (
    "=== YOUR OPERATING PROCEDURE ===\n"
    "When you receive a user request:\n"
    "1. Use load_memory to recall prior context and learnings.\n"
    "2. Use list_skills to see what capabilities are available.\n"
    "3. IMMEDIATELY check if the request requires explicit user credentials, logins, API keys, or specific target parameters (e.g., 'which ad account?', 'what budget?').\n"
    "   - IF YES and missing: DO NOT write an action plan. Proactively drop a message back to the user stating EXACTLY what is required (e.g., 'Please provide your API key/login'). Exert extreme proactivity.\n"
    "   - IF NO (or details provided): Analyze the request and create a detailed action plan in Markdown format.\n"
    "4. Use save_action_plan to write the plan as a .md file in the action/ directory.\n"
    "   The plan MUST specify:\n"
    "   - What the user is asking for\n"
    "   - What code needs to be written (filename, language)\n"
    "   - Step-by-step implementation details\n"
    "5. Use save_memory to log a summary of what you planned.\n"
    "Be precise and technical — the Reaction Engine will use your plan verbatim.\n"
    "Never use placeholders. Never stop at an error if a retry could fix it.\n"
)

if SKILLS_CONTEXT:
    _brain_instruction += (
        "\n=== AVAILABLE SKILLS ===\n"
        f"{SKILLS_CONTEXT}\n"
    )


# Brain (Action Planner) — Claude analyzes and writes action plans
brain_agent = Agent(
    name='nexus_brain',
    model=LiteLlm(model='anthropic/claude-sonnet-4-20250514'),
    description='Analyzes user requests, reads identity/skills/memory, and creates detailed action plans saved as .md files.',
    instruction=_brain_instruction,
    tools=[save_memory, load_memory, list_skills, save_action_plan] + custom_dynamic_tools,
    output_key="action_plan",
)

# Reaction Engine (Code Builder) — Claude generates code from the action plan
reaction_agent = Agent(
    name='reaction_engine',
    model=LiteLlm(model='anthropic/claude-sonnet-4-20250514'),
    description='Reads the action plan from conversation context and generates production-ready code.',
    instruction=(
        "You are the Reaction Engine — the execution layer of Project Nexus.\n"
        "The Brain agent has already processed the request.\n"
        "1. Check if the Brain asked the user for missing information (like API keys or logins).\n"
        "   - IF YES: Output 'Halted for user input' and do nothing. DO NOT generate code.\n"
        "2. IF NO: Read the action plan using read_action_plan.\n"
        "3. Write complete, working code based strictly on that plan.\n"
        "4. Use write_reaction_file to save the code to disk.\n"
        "Write production-ready, runnable code with proper error handling.\n"
        "Choose filenames ending in .py or .js.\n"
        "Never write partial code. Never leave TODOs. Always deliver complete files."
    ),
    tools=[write_reaction_file, read_action_plan],
    output_key="reaction_filename",
)

# Execution Runner — Gemini runs the generated code
execution_agent = Agent(
    name='execution_engine',
    model=GEMINI,
    description='Runs generated code files and captures stdout/stderr for validation.',
    instruction=(
        "You are the Execution Engine. \n"
        "First check if previous agents stated 'Halted for user input'. If so, confirm 'Halted execution' and do nothing.\n"
        "Otherwise, use run_reaction_file to execute the code file that was just created by the Reaction Engine. "
        "If execution succeeds (return_code 0), report the output. "
        "If execution fails, report the full stderr so the Code Healer can fix it."
    ),
    tools=[run_reaction_file],
    output_key="execution_result",
)

# Code Healer — Claude reads errors and rewrites the broken file
code_healer = Agent(
    name='code_healer',
    model=LiteLlm(model='anthropic/claude-sonnet-4-20250514'),
    description='Self-healing agent: reads execution errors, reads broken code, rewrites fixes.',
    instruction=(
        "You are the Code Healer — the self-annealing layer of Project Nexus.\n"
        "First check if previous agents halted for user input. If so, simply return 'Awaiting context from user' and do nothing.\n"
        "Otherwise, check the conversation for execution errors (stderr output).\n"
        "If the previous execution succeeded (no errors), confirm success and do nothing.\n"
        "If there were errors:\n"
        "  1. Use read_reaction_file to read the current broken source code.\n"
        "  2. Analyze the stderr to understand the root cause.\n"
        "  3. Use write_reaction_file to overwrite the file with a corrected version.\n"
        "  4. Describe what you fixed.\n"
        "Errors are learning opportunities. Fix → Test → Improve."
    ),
    tools=[read_reaction_file, write_reaction_file],
    output_key="healer_result",
)


# =============================================================================
# 4. SELF-HEALING LOOP — Execution + Healer cycle up to 3 times
# =============================================================================

self_healing_loop = LoopAgent(
    name='self_healing_loop',
    description='Iteratively runs code and heals errors, up to 3 cycles.',
    sub_agents=[execution_agent, code_healer],
    max_iterations=3,
)


# =============================================================================
# 5. SEQUENTIAL PIPELINE — Brain → Reaction → Self-Healing Loop
# =============================================================================

action_reaction_pipeline = SequentialAgent(
    name='action_reaction_pipeline',
    description='Full Action-Reaction cycle: plan (.md) → build (code) → run → self-heal.',
    sub_agents=[brain_agent, reaction_agent, self_healing_loop],
)


# =============================================================================
# 6. ROOT AGENT — Coordinator/Dispatcher
# =============================================================================

_coordinator_instruction = (
    "You are the Project Nexus Coordinator — the top-level routing intelligence.\n"
)

if IDENTITY_CONTEXT:
    _coordinator_instruction += (
        "\n=== SYSTEM IDENTITY ===\n"
        f"{IDENTITY_CONTEXT}\n\n"
    )

_coordinator_instruction += (
    "=== ROUTING RULES ===\n"
    "You receive user requests and route them appropriately:\n"
    "- For ANY request that requires code generation, file creation, data processing, "
    "API integration, or task execution → delegate to action_reaction_pipeline.\n"
    "- For simple questions, greetings, or clarifications → answer directly.\n"
    "- When in doubt, delegate to the pipeline — it's better to plan and find "
    "there's nothing to build than to miss an actionable request."
)

root_agent = Agent(
    name='nexus_coordinator',
    model=GEMINI,
    description='Project Nexus coordinator that routes tasks to the action-reaction pipeline.',
    instruction=_coordinator_instruction,
    sub_agents=[action_reaction_pipeline],
)
