# MemoryKept 🧠💛

> **Your AI-powered relationship memory companion — never forget what matters most about the people you love.**

MemoryKept is an intelligent multi-agent system built on Google ADK that helps you track friends' profiles, log shared memories, and generate deeply personalized gifts, cards, and experiences — all tailored to each person's unique interests, milestones, and shared history.

---

## Prerequisites

- **Python 3.11+** — [Download](https://www.python.org/downloads/)
- **uv** — Fast Python package manager: `pip install uv` or see [docs](https://docs.astral.sh/uv/getting-started/installation/)
- **Gemini API Key** — Get yours free at [aistudio.google.com/apikey](https://aistudio.google.com/apikey)

---

## Quick Start

```bash
git clone <repo-url>
cd memory-kept
cp .env.example .env   # add your GOOGLE_API_KEY
uv sync
# On Windows:
uv run adk web app --host 127.0.0.1 --port 18081 --reload_agents
# On macOS/Linux:
make playground
```

Then open **http://localhost:18081** in your browser.

---

## Architecture

```
                ┌─────────────────────────────────────────┐
                │            MemoryKept Workflow            │
                └─────────────────────────────────────────┘
                                    │
                                   START
                                    │
                                    ▼
                    ┌───────────────────────────┐
                    │    security_checkpoint     │  ← PII scrub, injection detect
                    └───────────────────────────┘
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
              │    human_approval    │  ← ✋ HITL pause
              └──────────────────────┘
                  │            │
               [revise]    [approve]
                  │            │
                  ▼            ▼
       ┌──────────────┐  ┌───────────────────┐
       │run_orchestrat│  │  finalize_output   │
       │  or (rerun)  │  └───────────────────┘
       └──────────────┘

MCP Server (stdio) — Connected to profile_tracker & creative_designer:
  ├── get_contact_profile
  ├── create_or_update_contact
  ├── log_relationship_memory
  ├── list_contacts
  └── save_draft_design

Sub-agents via Orchestrator (AgentTool):
  ├── profile_tracker  → reads/writes contact profiles & memories
  └── creative_designer → designs bespoke gifts, cards, webpages
```

---

## How to Run

```bash
# Interactive playground UI (recommended for testing):
uv run adk web app --host 127.0.0.1 --port 18081 --reload_agents   # Windows
make playground                                                        # macOS/Linux

# Local web server (FastAPI mode):
make run
```

---

## Sample Test Cases

### Test Case 1 — View a Friend Profile
**Input:**
```
List all my contacts, then show me the full profile for Sarah.
```
**Expected:** `profile_tracker` agent is invoked via MCP. Displays all stored contacts, then retrieves Sarah's profile with birthday, interests, memories.
**Check:** Profile JSON is shown in the playground response panel.

---

### Test Case 2 — Log a Memory and Plan a Birthday
**Input:**
```
Log this memory for Alex: "We stayed up till 3am talking about space exploration at my rooftop party last summer." 
Then plan a unique birthday experience for Alex — their birthday is June 30th, budget $80, interests: astronomy, cooking, indie music.
```
**Expected:** 
1. `profile_tracker` logs the memory via MCP → `log_relationship_memory`
2. `creative_designer` generates a personalized birthday plan incorporating space + cooking + music themes within $80
3. `human_approval` pauses for your review
**Check:** Human approval prompt appears asking to approve or revise the proposal.

---

### Test Case 3 — Revise a Draft Design
**Input (after receiving a draft proposal):**
```
I'd like the card to emphasize the rooftop memory more and add a stargazing kit gift idea.
```
**Expected:** `run_orchestrator` reruns with the revision feedback from `ctx.state`. `creative_designer` updates the draft with the new emphasis and gift idea.
**Check:** Updated proposal is returned with the specific changes applied.

---

## Troubleshooting

| Error | Cause | Fix |
|-------|-------|-----|
| `no agents found` | Wrong agent directory name | Use `app` — the folder containing `agent.py` |
| `Got unexpected extra arguments` | Windows `*` wildcard expansion in `make playground` | Run: `uv run adk web app --host 127.0.0.1 --port 18081 --reload_agents` |
| `404 Not Found` on first query | Retired model (gemini-1.5-*) | Set `GEMINI_MODEL=gemini-2.5-flash` in `.env` |
| Port 18081 already in use | Stale server process | Run: `Get-Process -Id (Get-NetTCPConnection -LocalPort 18081 -ErrorAction SilentlyContinue).OwningProcess \| Stop-Process -Force` |

> ⚠ **Windows hot-reload note:** After any code change, you MUST fully stop and restart the server. Hot-reload is not functional on Windows due to event loop conflicts.

---

## Push to GitHub

1. Create a new repo at https://github.com/new
   - Name: `memory-kept`
   - Visibility: Public or Private
   - Do NOT initialize with README (you already have one)

2. In your terminal, navigate into your project folder:
   ```bash
   cd memory-kept
   git init
   git add .
   git commit -m "Initial commit: memory-kept ADK agent"
   git branch -M main
   git remote add origin https://github.com/<your-username>/memory-kept.git
   git push -u origin main
   ```

3. Verify `.gitignore` includes:
   ```
   .env          ← your API key — must NEVER be pushed
   .venv/
   __pycache__/
   *.pyc
   .adk/
   ```

> ⚠ **NEVER push `.env` to GitHub.** Your API key will be exposed publicly.

---

## Assets

### Architecture Diagram
![MemoryKept Agent Workflow](assets/architecture_diagram.png)

### Cover Banner
![MemoryKept Cover Banner](assets/cover_page_banner.png)

---

## Demo Script

See [DEMO_SCRIPT.txt](DEMO_SCRIPT.txt) for the full spoken narration.
