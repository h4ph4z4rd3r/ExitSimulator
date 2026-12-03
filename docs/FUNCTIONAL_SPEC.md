# Contract Exit Simulator — Design Plan & Functional Specifications

**Version:** 1.0  
**Date:** 2026-12-03  
**Status:** Draft Baseline

---

## 1. Executive Summary & Purpose

The **Contract Exit Simulator** is an interactive, multi-agent tabletop and operational stress-testing platform for validating contractual exit plans (such as DORA-compliant ICT third-party exit strategies). It places one or more human participants into designated organizational roles while AI-driven role agents portray the remaining roles, all reacting to a time-stepped scenario guided by the organization's actual **Exit Plan** and **Contract**.

During execution, an **Orchestrator** drives the scenario timeline, injects events, coordinates turns, and maintains a structured **Simulation Log** capturing interactions, findings, validated/broken assumptions, and outcomes. Upon completion, the system synthesizes **Lessons Learned**, actionable **Remedial Actions** mapped back to specific sections and owners in the Exit Plan, and a **Test of Effectiveness (ToE) Evaluation** score and report.

---

## 2. Domain Context & Core Concepts

Based on the reference artifacts in `docs_examples/` and `scenarios/`, the simulator models the following domain entities:

| Concept | Description | Example / Source |
| :--- | :--- | :--- |
| **Contract** | Governing legal agreement defining SLAs, RTO/RPO, termination rights, transition assistance, step-in rights, escrow, and data portability clauses. | `docs_examples/fictive contract.txt` (CPT-NB-2023-0047) |
| **Exit Plan** | The authoritative operational and strategic playbook containing exit triggers, RACI matrix, escalation paths, CIF tolerances, assumptions register, BCM continuity procedures, transition runbooks, and ToE success criteria. | `docs_examples/fictive exit plan 2.txt` / `Fictive Exit Plan.pdf` |
| **Scenario** | A prepared stress/test event specification defining initial state, time-ordered ticks (`event_timeline`), public vs. hidden (`orchestrator_only_info`) intelligence, inject suggestions, and role definitions. | `scenarios/payment_platform_failure.yaml`, `scenarios/geopolitical_risk_directive.yaml` |
| **Responsible Roles** | Neutral operational roles whose objectives and actions are derived strictly from the Exit Plan (e.g., `Contract Owner`, `Process Owner`, `Exit Manager`). | `responsible_roles` in scenario YAML |
| **Supporting Roles** | Stakeholder/specialist roles with distinct behavioral profiles, objectives, and scenario-specific instructions layered on top of Exit Plan responsibilities (e.g., `CIO`, `Security Lead`, `Legal Counsel`, `BCM Manager`). | `supporting_roles` in scenario YAML |
| **Simulation Log** | Chronological, auditable record of role communications, decisions, orchestrator injects, **Findings**, **Assumptions** (tested/validated/violated), and **Outcomes**. | Generated per simulation run |
| **Post-Simulation Synthesis** | End-of-run analytical package containing **Lessons Learned**, prioritized **Remedial Actions** for the Exit Plan, and a structured **ToE Effectiveness Evaluation**. | Modeled after `scenarios/toe_effectiveness_evaluation.json` |

---

## 3. User Personas & Participation Modes

1. **Exercise Participant (Role Player):** Plays one (or optionally multiple) role(s), such as `Exit Manager` or `BCM Manager`. Receives public scenario updates, messages from agent roles, and Exit Plan guidance; submits decisions, questions, escalations, and actions.
2. **Exercise Facilitator / Orchestrator Operator (Optional Human-in-the-Loop):** Can observe hidden `orchestrator_only_info`, trigger optional `inject_suggestions` or ad-hoc curveballs, pause/advance ticks, and record manual facilitator notes.
3. **Auditor / Exit Plan Owner (Reviewer):** Reviews the Simulation Log, Lessons Learned, Remedial Actions, and ToE Evaluation to update the Exit Plan and satisfy regulatory auditability (e.g., DORA ToE testing).

---

## 4. Functional Requirements

### FR-1: Document Ingestion & Grounding
- **FR-1.1:** The system SHALL ingest an **Exit Plan** in plain text (`.txt`), Markdown (`.md`), or PDF (`.pdf`) format (supporting both English and Dutch reference documents).
- **FR-1.2:** The system SHALL ingest the associated **Contract** document (`.txt`, `.md`, `.pdf`) so agents and participants can reference exact contractual clauses (e.g., SLA breach thresholds, Clause 14.1 Transition Assistance, Clause 14.3 Step-In Rights).
- **FR-1.3:** The system SHALL parse or index key Exit Plan sections—Triggers, RACI Matrix, Escalation Paths, CIF & Tolerances, Assumptions Register, BCM Procedures, Runbook Phases, and ToE Criteria—into a structured `ExitPlanContext` available to the Orchestrator and Agents.

### FR-2: Scenario Loading & Configuration
- **FR-2.1:** The system SHALL load prepared scenarios in YAML (or JSON) conforming to the established scenario schema (`id`, `title`, `setting_the_scene`, `event_timeline`, `responsible_roles`, `supporting_roles`).
- **FR-2.2:** Before starting a run, the user SHALL select:
  - Target scenario file
  - Target Exit Plan and Contract files
  - One or more human-controlled role(s) (all remaining roles are assigned to AI agents)
  - Orchestration mode (Automated Orchestrator vs. Facilitator-assisted inject control)

### FR-3: Role-Based Interaction & Exit-Plan Adherence
- **FR-3.1:** Agent-controlled **Responsible Roles** SHALL derive their objectives, decision authority, and actions strictly from the Exit Plan (RACI, runbook phase, trigger rules) and Contract.
- **FR-3.2:** Agent-controlled **Supporting Roles** SHALL act according to their scenario `profile`, `objectives`, and `instructions` while consulting and referencing the Exit Plan.
- **FR-3.3:** Agents SHALL stay in character, address specific roles or the War Room as appropriate, and avoid leaking `orchestrator_only_info` unless explicitly revealed through an orchestrator inject or discovery action.
- **FR-3.4:** Human players SHALL be able to send messages to individual roles or broadcast to all participants, request specific Exit Plan sections/contract clauses, declare triggers/escalations, or pass/advance to the next round.

### FR-4: Simulation Orchestration & Timeline Control
- **FR-4.1:** The Orchestrator SHALL advance the simulation through discrete **Ticks** defined in `event_timeline` (e.g., Hour 1, Hour 3, Hour 5, Day 3), updating simulated timestamps and `cif_status` (e.g., `NORMAL`, `DEGRADED`, `BREACHED`, `RECOVERED`).
- **FR-4.2:** Within each tick, the Orchestrator SHALL run structured interaction rounds:
  1. Present `public_info` (and any triggered injects) to all roles.
  2. Solicit responses/actions from active roles (human and AI agents) in a coherent turn order, allowing multi-turn back-and-forth within the tick until consensus, escalation, or round limit is reached.
  3. Evaluate whether conditions warrant injecting `inject_suggestions` or updating system state (`cif_status`, active phase, triggered clauses).
- **FR-4.3:** The Orchestrator SHALL prevent infinite agent-to-agent loops via configurable max turns per tick and explicit turn-yielding rules.

### FR-5: Simulation Logging (Interactions, Findings, Assumptions, Outcomes)
- **FR-5.1:** Every message, action, state transition, and inject SHALL be appended to an immutable chronological **Simulation Log** with both wall-clock and simulated timestamps.
- **FR-5.2:** During or after each tick, the Orchestrator (and optionally human facilitator) SHALL automatically extract and tag structured log annotations:
  - **Findings:** Observed gaps, coordination bottlenecks, SLA/regulatory breaches, or effective responses (e.g., *"Legal verification of SLA breach delayed step-in assessment"*).
  - **Assumptions:** Explicit or implicit assumptions surfaced or tested during the tick, linked where possible to the Exit Plan's Assumptions Register (e.g., `A2: API access remains available`, `A5: Fallback engine handles 70% load`), marked as `VALIDATED`, `CHALLENGED`, or `VIOLATED`.
  - **Outcomes:** Concrete decisions taken, triggers activated, escalations executed, and CIF state changes at the end of the tick.

### FR-6: Post-Simulation Synthesis & Remedial Actions
- **FR-6.1:** At simulation end, the Synthesis Engine SHALL analyze the full Simulation Log against the Exit Plan and Contract to produce:
  1. **Lessons Learned:** Concise narrative and categorized takeaways covering what worked, what failed, and unexpected dynamics.
  2. **Remedial Actions:** A structured, prioritized action list targeting specific Exit Plan sections (e.g., *"Section 2.2 RACI"*, *"Section 3.2 BCM"*, *"Section 2.7 Assumptions"*), detailing the gap, proposed Exit Plan update, recommended owner role, priority (`CRITICAL`/`HIGH`/`MEDIUM`/`LOW`), and target SLA/lead time (consistent with Exit Plan Section 5.6).
  3. **Test of Effectiveness (ToE) Evaluation:** Structured JSON matching the schema of `scenarios/toe_effectiveness_evaluation.json` (overall rating, key critical success factors, priority remediations, 5+ scored dimensions with question-level `YES`/`PARTIAL`/`NO`, evidence, gaps, and `toe_improvement_feedback`).
- **FR-6.2:** All outputs SHALL be exportable as both machine-readable JSON/JSONL and human-readable Markdown reports.

### FR-7: Reproducibility & Offline/Dry-Run Support
- **FR-7.1:** The simulator SHALL support a deterministic mock/offline mode (no external LLM API required) for testing, CI verification, and walkthroughs.
- **FR-7.2:** Every simulation run SHALL persist its full configuration, seed/inputs, and logs under a dedicated run directory so runs can be inspected, audited, or replayed.

---

## 5. Non-Functional Requirements

| Category | Requirement |
| :--- | :--- |
| **Auditability** | Complete traceability from any ToE score or Remedial Action back to the exact tick and Simulation Log entry (`event_id`). |
| **Extensibility** | Clean interfaces for swapping LLM backends (Gemini, OpenAI, Anthropic, local/mock), adding document parsers, or adding a Web UI/API on top of the core engine. |
| **Language Support** | Must handle English scenarios interacting with Dutch or English Exit Plans/Contracts seamlessly. |
| **Safety & Isolation** | Clear boundary between `public_info` and `orchestrator_only_info` in prompts and logs so agent roles do not cheat by reading hidden orchestrator state. |
| **Usability** | Clean, readable terminal UX (Rich panels, role color-coding, clear prompts) for the CLI MVP. |

---

## 6. Phased Delivery Plan

1. **Phase 1 — Foundation & Domain Contracts (Current Setup):**
   - Functional & Technical Specifications (`docs/`).
   - Python package structure (`src/exit_simulator/`), Pydantic v2 domain models validated against existing `scenarios/*.yaml` and `toe_effectiveness_evaluation.json`, logging primitives, LLM abstraction + mock provider, CLI validation commands, unit tests, and Git initialization.
2. **Phase 2 — Document Ingestion & Exit Plan Indexing:**
   - PDF text extraction support alongside `.txt`/`.md`.
   - Structured Exit Plan parser (extracting triggers, RACI, assumptions, CIF tolerances, runbook phases, ToE criteria) and clause indexer for Contracts.
3. **Phase 3 — Interactive Multi-Agent Orchestration:**
   - Full LLM-backed Role Agents and Orchestrator Observer.
   - Interactive CLI War Room loop (human turn input, `@role` addressing, Exit Plan lookup command, facilitator inject controls, real-time Finding/Assumption/Outcome extraction).
4. **Phase 4 — Synthesis & ToE Reporting Engine:**
   - End-of-simulation Synthesizer generating `lessons_learned.md`, `remedial_actions.json`, and `toe_evaluation.json`.
   - Automated diff/patch suggestions for updating the Exit Plan document.
5. **Phase 5 — Web UI & Multi-User Support (Future):**
   - FastAPI + WebSocket server (leveraging `uvicorn`) for browser-based War Room, multi-human role play, and visual timeline/log inspection.
