# MemoryKept — Submission Write-Up

## Problem Statement

Modern life is busy. We forget birthdays, anniversaries, and the small details that make relationships meaningful — what a friend loves, what memory you both share, what gift would genuinely move them. Generic gifts and missed milestones damage relationships. There is no intelligent system that tracks the *texture* of a relationship and uses it to drive truly personal gestures.

**MemoryKept** solves this: an AI-powered relationship memory companion that tracks contact profiles, logs shared memories and inside jokes, detects upcoming milestones, and then generates deeply personalized gift experiences, interactive webpage cards, and event concepts — all tailored to each unique person.

---

## Solution Architecture

```
                ┌─────────────────────────────────────────┐
                │            MemoryKept Workflow            │
                └─────────────────────────────────────────┘
                                    │
                                   START
                                    │
                                    ▼
                    ┌───────────────────────────┐
                    │    security_checkpoint     │  ← PII scrub, injection detect,
                    └───────────────────────────┘    harassment filter + audit log
                          │              │
                       [safe]         [unsafe]
                          │              │
                          ▼              ▼
              ┌──────────────────┐  ┌──────────────────┐
              │  run_orchestrator│  │  security_alert   │
              └──────────────────┘  └──────────────────┘
                          │
                          ▼
              ┌──────────────────────┐
              │    human_approval    │  ← ✋ HITL pause (RequestInput)
              └──────────────────────┘
                  │            │
               [revise]    [approve]
                  │            │
                  ▼            ▼
       ┌──────────────┐  ┌───────────────────┐
       │run_orchestrat│  │  finalize_output   │
       │  or (rerun)  │  └───────────────────┘
       └──────────────┘

MCP Server (stdio) tools used by profile_tracker & creative_designer:
  ├── get_contact_profile     → retrieve friend data
  ├── create_or_update_contact → store birthday, interests, budget
  ├── log_relationship_memory  → log inside jokes, shared moments
  ├── list_contacts            → enumerate all tracked people
  └── save_draft_design        → persist HTML/text gift proposals to disk
```

---

## Concepts Used

### ADK Multi-Agent (Workflow + LlmAgent + AgentTool + ctx.state)
**File:** `app/agent.py`

- **Workflow graph** (`google.adk.workflow.Workflow`) with 5 function nodes and directed conditional edges
- **Orchestrator LlmAgent** (`orchestrator`) that delegates via `AgentTool` to two specialized sub-agents
- **`profile_tracker`** LlmAgent — manages contact data and memory logs
- **`creative_designer`** LlmAgent — generates bespoke gift experiences and interactive card designs
- **`ctx.state`** used for sharing `orchestrator_output`, `revision_feedback`, and `security_alert_reason` across nodes
- **`rerun_on_resume=True`** on `run_orchestrator` and `human_approval` for HITL loop

### MCP Server (3+ tools, wired to 2+ agents)
**File:** `app/mcp_server.py`

Built with `FastMCP` (MCP Python SDK) over **stdio transport**. Exposes 5 domain-specific tools:

| Tool | Purpose | Used By |
|------|---------|---------|
| `get_contact_profile` | Retrieve a friend's profile (birthday, interests, memories) | `profile_tracker`, `creative_designer` |
| `create_or_update_contact` | Create or update a contact with birthday, interests, budget | `profile_tracker` |
| `log_relationship_memory` | Append inside jokes and shared memories to a profile | `profile_tracker` |
| `list_contacts` | Enumerate all tracked contacts | `profile_tracker` |
| `save_draft_design` | Save a finalized card/gift proposal as an HTML file | `creative_designer` |

Data is persisted as JSON files in a `data/` directory; draft proposals are saved to `drafts/`.

### Security
**File:** `app/agent.py` — `security_checkpoint` node

| Control | Implementation | Reason |
|---------|---------------|--------|
| **PII Scrubbing** | Regex strips email addresses and phone numbers before processing | Protects sensitive contact data from leaking into logs |
| **Prompt Injection Detection** | Keyword list check for "ignore all previous", "system prompt", "jailbreak", "bypass restrictions", etc. → CRITICAL audit + `unsafe` route | Prevents adversarial hijacking of the relationship AI |
| **Harassment / Stalking Filter** | Keywords: "stalk", "harass", "threaten", "blackmail" → WARNING audit + `unsafe` route | Domain-specific: prevents abuse of contact tracking for harmful purposes |
| **Structured JSON Audit Log** | Every security event logged with `timestamp`, `severity` (INFO/WARNING/CRITICAL), `event`, `details` | Traceability and accountability for every agent decision |

### Agents CLI
- Scaffolded with `agents-cli scaffold create memory-kept --deployment-target agent_runtime`
- `GEMINI.md` generated by agents-cli for AI-assisted development context
- `agents-cli-manifest.yaml` present with project metadata
- Playground launch: `uv run adk web app --host 127.0.0.1 --port 18081 --reload_agents`

---

## Security Design

The `security_checkpoint` node sits at the entry point of the workflow — **before any agent receives user input**. This is a deliberate security-by-design choice: no LLM, no MCP tool, no state mutation happens until the input has been validated.

1. **PII Scrubbing** — Emails and phone numbers are redacted with regex before the sanitized text is forwarded to the orchestrator. This ensures no user-submitted PII reaches the agent's context or the audit logs.
2. **Prompt Injection Detection** — Common jailbreak and override keywords are scanned. A match immediately routes to `security_alert` (a terminal node that explains the block) without touching the LLMs.
3. **Harassment Filter** — The relationship-tracking domain creates specific risk: someone could attempt to use MemoryKept to facilitate stalking or bullying. This dedicated filter catches those intent signals.
4. **Audit Logging** — Every checkpoint result (pass or fail) generates a structured JSON log at INFO, WARNING, or CRITICAL severity. This provides a complete audit trail without exposing the user's raw input.

---

## MCP Server Design

The MCP server (`app/mcp_server.py`) runs as a subprocess via **stdio transport** — no network port, no authentication configuration needed, automatically managed by the ADK `McpToolset`.

| Tool | Design Decision |
|------|----------------|
| `get_contact_profile` | Returns full JSON profile; returns `status: not_found` (not an error) so agents can branch gracefully |
| `create_or_update_contact` | Merge-update (not overwrite) — existing fields are preserved when only partial data is supplied |
| `log_relationship_memory` | Auto-creates profile if it doesn't exist, so memory logging never fails |
| `list_contacts` | Scans the `data/` directory at call time — always up to date, no stale cache |
| `save_draft_design` | Writes to `drafts/` folder with sanitized filenames; returns the absolute path for easy retrieval |

---

## HITL Flow

The `human_approval` node (using `RequestInput`) pauses the workflow after the orchestrator produces a proposal:

1. The orchestrator generates a personalized gift/card proposal
2. Workflow pauses — the user sees the proposal and is asked: **"Approve or request modifications?"**
3. **If approved** → `finalize_output` formats and delivers the final `✨ MemoryKept Proposal (Approved) ✨`
4. **If revise** → `revision_feedback` is stored in `ctx.state`, `run_orchestrator` reruns with the feedback baked into the prompt, and the loop repeats

This ensures humans always have final say on what gets saved and what gets acted on.

---

## Demo Walkthrough

Refer to the three sample test cases in [README.md](README.md):

1. **Test Case 1** (View Profile) — Tests `profile_tracker` + `get_contact_profile` MCP tool
2. **Test Case 2** (Log Memory + Plan Birthday) — Tests full workflow: profile log → orchestrator → creative_designer → human approval pause
3. **Test Case 3** (Revise Draft) — Tests `rerun_on_resume` and `ctx.state`-driven revision loop

---

## Impact / Value Statement

Relationships are the foundation of human wellbeing. MemoryKept makes it effortless to be the thoughtful, attentive friend everyone deserves — regardless of a busy schedule or a forgetful memory. It gives everyone access to the kind of personalized attention that previously required significant time and emotional energy.

**Who benefits:**
- Individuals who want to maintain deep friendships across distance and time
- Caregivers managing relationships for elderly relatives
- Anyone who wants to celebrate the people they love with genuine, specific, meaningful gestures

MemoryKept doesn't just remind you of dates — it *remembers what matters* and helps you act on it beautifully.
