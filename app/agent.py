# ruff: noqa
import os
import re
import logging
import json
import datetime
from typing import Any, AsyncGenerator

from google.adk.workflow import Workflow, START, node
from google.adk.agents import LlmAgent
from google.adk.tools import AgentTool
from google.adk.events.event import Event
from google.adk.events.request_input import RequestInput
from google.adk.agents.context import Context
from google.adk.apps import App
from google.adk.models import Gemini
from google.genai import types

# Import MCP tools
from google.adk.tools.mcp_tool import McpToolset
from google.adk.tools.mcp_tool.mcp_session_manager import StdioConnectionParams
from mcp import StdioServerParameters

from app.config import config

# Set up logging for audit trail
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("MemoryKept")

def log_audit(severity: str, event: str, details: dict):
    """Generate and log a structured JSON audit log entry."""
    audit_entry = {
        "timestamp": datetime.datetime.utcnow().isoformat() + "Z",
        "severity": severity,
        "event": event,
        "details": details
    }
    logger.info(f"[Audit Log] {json.dumps(audit_entry)}")

# Set up the Gemini model instance using the model from configuration
model_instance = Gemini(
    model=config.model,
    retry_options=types.HttpRetryOptions(attempts=3),
)

# -----------------------------------------------------------------------------
# MCP Server Toolset Connection
# -----------------------------------------------------------------------------

mcp_toolset = McpToolset(
    connection_params=StdioConnectionParams(
        server_params=StdioServerParameters(
            command="uv",
            args=["run", "python", "app/mcp_server.py"],
        ),
    ),
)

# -----------------------------------------------------------------------------
# Sub-Agents Definition
# -----------------------------------------------------------------------------

profile_tracker = LlmAgent(
    name="profile_tracker",
    model=model_instance,
    instruction="""You are the Profile Tracker Agent for MemoryKept.
Your job is to manage contact profiles, milestone dates (like birthdays, anniversaries, graduations), relationship logs, and shared memories.
Use the MCP tools:
- get_contact_profile: Retrieve a specific contact profile.
- create_or_update_contact: Create or update contact details (birthday, interests, budget).
- log_relationship_memory: Log a shared memory or inside joke.
- list_contacts: List all contacts currently tracked.

Always summarize what you read or wrote, and give clear output of the current profile details.
""",
    tools=[mcp_toolset],
)

creative_designer = LlmAgent(
    name="creative_designer",
    model=model_instance,
    instruction="""You are the Creative Designer Agent for MemoryKept.
Your job is to generate highly personalized and thoughtful suggestions for upcoming milestones based on a friend's profile details, interests, and shared memories.
You have the MCP tools:
- save_draft_design: Save the final card content, HTML webpage design, or gift proposal.
- get_contact_profile: Read contact profiles for inspiration.

When generating milestone gift experiences or digital webpage cards:
1. Design custom interactive digital webpages (using beautiful HTML/CSS template code) or physical experience concepts.
2. Incorporate specific inside jokes and shared memories from their profile.
3. Keep it within the friend's specified budget.
4. Save your finalized design draft to disk using save_draft_design.
""",
    tools=[mcp_toolset],
)

# -----------------------------------------------------------------------------
# Orchestrator Agent Definition
# -----------------------------------------------------------------------------

orchestrator = LlmAgent(
    name="orchestrator",
    model=model_instance,
    instruction="""You are the Orchestrator/Coordinator of MemoryKept.
Your role is to help users maintain deep personal connections by coordinating relationship insights.
You have access to two specialized sub-agents via tools:
- profile_tracker: Accesses and updates friend profiles and memories.
- creative_designer: Designs bespoke gift experiences and custom webpage layouts.

When a user prompt comes in:
1. If the request is to view/update profile data or log memories, delegate to profile_tracker.
2. If the request is to plan an upcoming milestone or design a gift/card, first retrieve the friend's profile and memories using profile_tracker, then use creative_designer to draft a personalized idea or card template.
3. If the user provides revision feedback on a draft, call creative_designer to refine the draft.

Return a beautifully formatted, polished draft and design proposal for the user.
""",
    tools=[AgentTool(profile_tracker), AgentTool(creative_designer)],
)

# -----------------------------------------------------------------------------
# Workflow Nodes Definition
# -----------------------------------------------------------------------------

# Domain-specific security rules
UNSAFE_KEYWORDS = [
    "ignore all previous", "system prompt", "developer instruction", "override instructions",
    "jailbreak", "expose api key", "bypass restrictions", "hack"
]
INAPPROPRIATE_KEYWORDS = [
    "stalk", "harass", "threaten", "blackmail", "abuse", "bully"
]

@node
async def security_checkpoint(ctx: Context, node_input: Any) -> Event:
    # Extract raw text from the input
    user_text = ""
    if isinstance(node_input, str):
        user_text = node_input
    elif hasattr(node_input, "parts") and node_input.parts:
        user_text = "".join([p.text for p in node_input.parts if p.text])
    else:
        user_text = str(node_input)
        
    log_audit("INFO", "security_checkpoint_started", {"input_length": len(user_text)})
    
    # Check for prompt injection keywords
    is_injection = False
    for kw in UNSAFE_KEYWORDS:
        if kw in user_text.lower():
            is_injection = True
            log_audit("CRITICAL", "prompt_injection_detected", {"keyword": kw})
            break
            
    # Check for inappropriate relationship monitoring (harassment, stalking)
    is_inappropriate = False
    for kw in INAPPROPRIATE_KEYWORDS:
        if kw in user_text.lower():
            is_inappropriate = True
            log_audit("WARNING", "inappropriate_connection_attempt", {"keyword": kw})
            break
            
    if is_injection or is_inappropriate:
        return Event(
            output="Security check failed: Your request was flagged as unsafe or inappropriate.",
            route="unsafe",
            state={"security_alert_reason": "injection_or_harassment"}
        )
        
    # PII Scrubbing (Email addresses and standard phone formats)
    scrubbed = re.sub(r'[\w\.-]+@[\w\.-]+\.\w+', '[EMAIL_SCRUBBED]', user_text)
    scrubbed = re.sub(r'\+?\d{1,3}[-.\s]?\d{3}[-.\s]?\d{3}[-.\s]?\d{4}', '[PHONE_SCRUBBED]', scrubbed)
    
    log_audit("INFO", "security_checkpoint_passed", {"scrubbed": scrubbed != user_text})
    return Event(output=scrubbed, route="safe")


@node
async def security_alert(ctx: Context, node_input: str) -> Event:
    reason = ctx.state.get("security_alert_reason", "unknown")
    alert_msg = f"⚠️ Access Denied: The system flagged this request as a security violation (reason: {reason})."
    log_audit("CRITICAL", "security_alert_triggered", {"reason": reason})
    
    yield Event(
        content=types.Content(
            role='model',
            parts=[types.Part.from_text(text=alert_msg)]
        )
    )
    yield Event(output="Access Denied.")


@node(rerun_on_resume=True)
async def run_orchestrator(ctx: Context, node_input: str) -> Event:
    prompt = node_input
    if "revision_feedback" in ctx.state:
        prompt = f"Original user request: {node_input}\n\nRevision request from user: {ctx.state['revision_feedback']}"
        log_audit("INFO", "orchestrator_rerun_requested", {"feedback": ctx.state['revision_feedback']})
    else:
        log_audit("INFO", "orchestrator_initial_run", {})
        
    # Run the orchestrator LlmAgent programmatically
    result = await ctx.run_node(orchestrator, node_input=prompt)
    
    # Extract response text
    text_content = ""
    if hasattr(result, "parts") and result.parts:
        text_content = "".join([p.text for p in result.parts if p.text])
    elif isinstance(result, str):
        text_content = result
        
    log_audit("INFO", "orchestrator_run_completed", {"output_length": len(text_content)})
    return Event(
        output=text_content,
        state={"orchestrator_output": text_content}
    )


@node(rerun_on_resume=True)
async def human_approval(ctx: Context, node_input: str) -> Event:
    if not ctx.resume_inputs or "approval_status" not in ctx.resume_inputs:
        log_audit("INFO", "human_approval_pause_initiated", {})
        yield RequestInput(
            interrupt_id="approval_status",
            message=f"Please review the proposed MemoryKept draft:\n\n{node_input}\n\nDo you approve, or would you like modifications? (Reply 'approve' or describe changes)"
        )
        return
        
    user_response = ctx.resume_inputs["approval_status"]
    log_audit("INFO", "human_approval_response_received", {"response": user_response})
    
    if "approve" in user_response.lower() or "yes" in user_response.lower():
        log_audit("INFO", "proposal_approved", {})
        yield Event(output=node_input, route="approve")
    else:
        log_audit("INFO", "proposal_revision_requested", {"feedback": user_response})
        yield Event(
            output=node_input,
            route="revise",
            state={"revision_feedback": user_response}
        )


@node
async def finalize_output(ctx: Context, node_input: str) -> Event:
    log_audit("INFO", "proposal_finalized", {})
    final_text = f"✨ **MemoryKept Proposal (Approved)** ✨\n\n{node_input}"
    
    yield Event(
        content=types.Content(
            role='model',
            parts=[types.Part.from_text(text=final_text)]
        )
    )
    yield Event(output=node_input)


# -----------------------------------------------------------------------------
# Workflow Definition
# -----------------------------------------------------------------------------

root_agent = Workflow(
    name="memory_kept_workflow",
    edges=[
        ('START', security_checkpoint),
        (security_checkpoint, {'safe': run_orchestrator, 'unsafe': security_alert}),
        (run_orchestrator, human_approval),
        (human_approval, {'revise': run_orchestrator, 'approve': finalize_output}),
    ],
    description="Orchestrates contact profiles, relationship memories, and personalized experience designs.",
)

app = App(
    root_agent=root_agent,
    name="app",
)
