# Agents and Prompt Testing

This guide is written for people who know SolidWorks well but are new to LLM agents and AI-assisted workflows.

## What Are Agents? (Plain-Language Overview)

If you know SolidWorks, think of agents like this:

| SolidWorks concept | Agent equivalent |
|----|-----|
| Design Intent | Your prompt — what you're trying to build |
| Custom toolbars / macros | Agents — specialists trained for specific tasks |
| Macro recorder | Skill — a reusable SOP the agent follows |

You write a prompt describing what you want (material, printer, geometry constraints). The agent's answer feeds directly into your SolidWorks MCP workflow.

---

## What Agents Are Available

Three specialist agents live in `.github/agents/`:

### `solidworks-print-architect`

**Use when:** Designing parts for 3D printing — tolerances, snap fits, overhangs, print orientation, build volume checks.

Example output includes:

- Material tradeoffs (PLA vs PETG vs ABS)
- Snap-fit clearance ranges with risk level
- Which face to put on the print bed and why
- Build volume check against your specific printer

### `solidworks-mcp-skill-docs`

**Use when:** Building SolidWorks MCP workflows, creating tutorials, planning tool sequences from sketch to feature.

Example output includes:

- Step-by-step MCP tool call sequence
- Decision table for tool selection
- Troubleshooting fallbacks
- Demo walkthrough using sample parts from your SolidWorks install

### `solidworks-research-validator`

**Use when:** Fact-checking material specs, looking up printer build volumes, comparing sourcing options before committing to geometry changes.

Example output includes:

- Short answer first
- Evidence table with source and confidence
- Recommended decision with risk level
- Open questions to resolve before CAD work

---

## How to Call the Agents

### Claude Code (This Tool)

The agents in `.github/agents/` are automatically available in Claude Code when you open this repo. Just describe what you need — Claude routes to the right specialist automatically.

### VS Code Copilot Chat

1. Open Copilot Chat (`Ctrl+Alt+I`).
2. Click the agent picker and select one of the three agents.
3. Submit your prompt.

## Example Prompts for SolidWorks Users

### You know the part, you need print guidance

```
solidworks-print-architect, manufacturability:
"Design a PETG clip-on cable cover for outdoor use.
 Printer: Bambu X1C (256x256x256 bed), 0.4mm nozzle, 0.2mm layer height.
 Give tolerance/clearance ranges and orientation guidance."
```

### You know the assembly, you need a workflow

```
solidworks-mcp-skill-docs, docs:
"Plan a step-by-step MCP workflow for creating the U-Joint assembly
 from the SolidWorks 2026 sample learn folder.
 Include tool names, fallback strategies, and troubleshooting."
```

### You need to verify a material spec before starting

```
solidworks-research-validator, manufacturability:
"Verify ABS vs PETG heat resistance for an enclosure mounted near a
 car engine bay. Ambient max ~80°C. What wall thickness is safe?"
```

### You want to check if a part fits the printer

```
solidworks-print-architect, manufacturability:
"I have an L-bracket: 180mm long, 80mm tall, 3mm thick.
 Does it fit a Prusa MK4 (250x210x220 bed)?
 Which face should be on the bed?"
```

---

## Prompts, Skills, and Agents (Mental Model for SolidWorks Engineers)

| Concept | SolidWorks equivalent | What it does in this project |
|---|---|---|
| Prompt | Your design brief / RFQ | Tells the agent exactly what to evaluate |
| Agent | A specialist engineer | Holds domain expertise and behavior rules |
| Skill | A validated SOP or checklist | Reusable instructions for focused tasks |

### Agents (`.github/agents/*.agent.md`)

Agents define the persona, scope, constraints, and output style for a specialist. They are plain Markdown files — you can read and edit them directly.

### Skills (`.github/skills/**/SKILL.md`)

Skills are invoked for a specific focused task. Example: `printer-profile-tolerancing` takes a printer model + material and outputs exact tolerance ranges for every joint type.

## Suggested Workflow

1. **Before geometry work** — run `solidworks-research-validator` to confirm material properties and printer specs.
2. **During design** — use `solidworks-print-architect` to check tolerances, orientation, and build volume fit.
3. **When building workflows** — use `solidworks-mcp-skill-docs` to plan the MCP tool sequence and generate tutorial docs.
