# Contract Exit Simulator — Technical Specifications

**Version:** 1.0  
**Date:** 2026-12-03  
**Target Runtime:** Python 3.12+

---

## 1. Architecture Overview

The Contract Exit Simulator follows a modular, layered Python architecture (`src/exit_simulator/`) separating domain schemas, document ingestion, LLM integration, simulation orchestration, structured logging, post-run synthesis, and user interface (CLI first, API/Web-ready).

```text
+-------------------------------------------------------------------+
|                        CLI / Future Web UI                        |
|                    (Click + Rich / FastAPI)                       |
+---------------------------------+---------------------------------+
                                  |
                                  v
+-------------------------------------------------------------------+
|                       SimulationEngine                            |
|  - Tick lifecycle & simulated clock                               |
|  - Visibility barrier (public_info vs orchestrator_only_info)     |
|  - Turn scheduling (Human <-> RoleAgents)                         |
|  - Dynamic inject evaluation & state transitions                  |
+--------+---------------------+--------------------+---------------+
         |                     |                    |
         v                     v                    v
+-----------------+   +------------------+   +----------------------+
|   RoleAgents    |   | SimulationLogger |   |     Synthesizer      |
| - Responsible   |   | - JSONL events   |   | - Lessons Learned    |
| - Supporting    |   | - Findings       |   | - Remedial Actions   |
| - Orchestrator  |   | - Assumptions    |   | - ToE Evaluation     |
+--------+--------+   | - Outcomes       |   +----------+-----------+
         |            +------------------+              |
         +---------------------+------------------------+
                               |
                               v
+-------------------------------------------------------------------+
|                     LLMProvider Abstraction                       |
|       MockLLMProvider (offline) | Gemini / OpenAI / Anthropic     |
+-------------------------------------------------------------------+
                               ^
                               |
+-------------------------------------------------------------------+
|                        Ingestion Layer                            |
|   Scenario YAML Loader | Exit Plan Parser | Contract Loader       |
+-------------------------------------------------------------------+
```

---

## 2. Technology Stack

| Component | Choice | Rationale |
| :--- | :--- | :--- |
| **Language** | Python 3.12+ | Modern typing, `dataclasses`, `asyncio`, clean ecosystem. |
| **Schema & Validation** | Pydantic v2 (`>=2.0`) | Strict validation of YAML scenarios, LLM structured outputs, logs, and ToE JSON. |
| **Configuration / Scenarios** | PyYAML (`>=6.0`) | Native parsing of existing `scenarios/*.yaml` files. |
| **CLI & Formatting** | Click (`>=8.1`) + Rich (`>=13.0`) | Composable subcommands and rich terminal tables/panels for War Room UX. |
| **Templating** | Jinja2 (`>=3.1`) | Clean prompt templates and Markdown report rendering. |
| **Testing** | Python `unittest` (pytest-compatible) | Zero extra dependencies required out of the box; works seamlessly with `pytest` too. |
| **Future Web Layer** | FastAPI + Uvicorn | `uvicorn` is already aligned for Phase 5 WebSocket War Room. |

---

## 3. Repository & Package Layout

```text
ExitSimulator/
├── .gitignore
├── pyproject.toml
├── README.md
├── docs/
│   ├── FUNCTIONAL_SPEC.md
│   └── TECHNICAL_SPEC.md
├── docs_examples/                  # Sample contracts & exit plans
├── scenarios/                      # Prepared scenario YAMLs & reference ToE JSON
├── runs/                           # Git-ignored simulation run artifacts
├── src/
│   └── exit_simulator/
│       ├── __init__.py
│       ├── config.py               # Runtime settings & directory paths
│       ├── cli.py                  # Click/Rich CLI entry point
│       ├── models/
│       │   ├── __init__.py
│       │   ├── scenario.py         # Scenario, EventTick, Role models
│       │   ├── exit_plan.py        # ExitPlanDocument, ContractDocument, structured sections
│       │   ├── simulation.py       # SimulationState, LogEntry, Finding, Assumption, Outcome
│       │   └── evaluation.py       # ToEEvaluation, RemedialAction, SynthesisReport
│       ├── ingestion/
│       │   ├── __init__.py
│       │   └── loader.py           # YAML, TXT/MD, and PDF (extensible) loaders
│       ├── llm/
│       │   ├── __init__.py
│       │   ├── base.py             # LLMProvider protocol & message types
│       │   └── mock.py             # Deterministic MockLLMProvider
│       ├── logging/
│       │   ├── __init__.py
│       │   └── sim_logger.py       # Append-only JSONL + structured artifact writer
│       ├── orchestration/
│       │   ├── __init__.py
│       │   └── engine.py           # SimulationEngine tick & turn coordinator
│       └── synthesis/
│           ├── __init__.py
│           └── synthesizer.py      # Post-simulation Lessons Learned, Remediations & ToE
└── tests/
    ├── test_models.py
    ├── test_ingestion.py
    └── test_simulation_flow.py
```

---

## 4. Core Data Models (`models/`)

### 4.1 Scenario Models (`models/scenario.py`)
Matches `scenarios/payment_platform_failure.yaml` and `scenarios/geopolitical_risk_directive.yaml`:
- `InitialState`: `timestamp: datetime`, `cif_status: str` (e.g., `NORMAL`, `DEGRADED`, `BREACHED`, `RECOVERED`).
- `SceneSetting`: `description: str`, `severity: Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"] | str`, `initial_state: InitialState`.
- `EventTick`: `tick: int`, `label: str`, `timestamp: datetime`, `public_info: str`, `orchestrator_only_info: str`, `inject_suggestions: list[str]`.
- `ResponsibleRole`: `role: str`, `description: str`.
- `SupportingRole`: `role: str`, `profile: str`, `objectives: list[str]`, `instructions: str`.
- `Scenario`: `id`, `title`, `setting_the_scene`, `event_timeline`, `responsible_roles`, `supporting_roles`, plus helper methods (`all_role_names()`, `get_tick(n)`).

### 4.2 Exit Plan & Contract Models (`models/exit_plan.py`)
- `ExitPlanDocument`:
  - `title: str`, `source_path: str`, `language: str`, `raw_text: str`
  - `sections: dict[str, str]` (e.g., parsed parts/subsections such as `2.1 Exit Triggers`, `2.2 RACI`, `2.7 Aannames-register`, `DEEL 3 BCM`, `DEEL 5 ToE`)
  - `extracted_assumptions: list[str]`
  - `extracted_triggers: list[str]`
- `ContractDocument`:
  - `title: str`, `source_path: str`, `raw_text: str`, `clauses: dict[str, str]`

### 4.3 Simulation State & Log Models (`models/simulation.py`)
- `RoleAssignment`: `role_name: str`, `category: Literal["responsible", "supporting"]`, `controller: Literal["human", "agent"]`.
- `InteractionMessage`: `event_id: str`, `tick: int`, `turn: int`, `sim_timestamp: datetime`, `wall_timestamp: datetime`, `sender: str`, `recipients: list[str]`, `content: str`, `referenced_plan_sections: list[str]`.
- `Finding`: `finding_id: str`, `tick: int`, `category: str`, `severity: Literal["INFO", "LOW", "MEDIUM", "HIGH", "CRITICAL"]`, `summary: str`, `evidence_event_ids: list[str]`, `plan_section_ref: str | None`.
- `AssumptionCheck`: `assumption_id: str | None`, `tick: int`, `statement: str`, `status: Literal["ASSUMED", "VALIDATED", "CHALLENGED", "VIOLATED"]`, `notes: str`, `evidence_event_ids: list[str]`.
- `OutcomeRecord`: `tick: int`, `decision: str`, `decided_by: str`, `cif_status_after: str`, `escalations: list[str]`, `notes: str`.
- `SimulationState`: `run_id`, `scenario_id`, `current_tick`, `cif_status`, `status` (`INITIALIZED`, `RUNNING`, `PAUSED`, `COMPLETED`), `role_assignments`, `injected_events`.

### 4.4 Synthesis & ToE Evaluation Models (`models/evaluation.py`)
Matches `scenarios/toe_effectiveness_evaluation.json`:
- `QuestionAssessment`: `question: str`, `answer: Literal["YES", "PARTIAL", "NO"]`, `evidence: str`, `gap: str`.
- `EvaluationDimension`: `name: str`, `score: int` (1–5), `question_assessment: list[QuestionAssessment]`, `score_justification: str`.
- `AssessmentSummary`: `overall_rating: str`, `key_critical_success_factors: list[str]`, `priority_remediations: list[str]`.
- `ToEEvaluation`: `assessment_summary`, `dimensions`, `toe_improvement_feedback: str`.
- `LessonLearned`: `lesson_id: str`, `title: str`, `category: str`, `observation: str`, `impact: str`, `evidence_ticks: list[int]`.
- `RemedialAction`: `action_id: str`, `title: str`, `target_exit_plan_section: str`, `gap_description: str`, `recommended_change: str`, `owner_role: str`, `priority: Literal["CRITICAL", "HIGH", "MEDIUM", "LOW"]`, `target_timeframe_days: int`.
- `SynthesisReport`: `run_id`, `scenario_id`, `generated_at`, `lessons_learned`, `remedial_actions`, `toe_evaluation`, `executive_summary`.

---

## 5. Orchestration Engine & Information Boundaries

### 5.1 Tick Execution Lifecycle
For each `EventTick` in `scenario.event_timeline`:
1. **Tick Initialization:** Engine updates `sim_timestamp` and broadcasts `tick.public_info` to all participants. `tick.orchestrator_only_info` is kept strictly in the Orchestrator context.
2. **Inject Evaluation:** Orchestrator decides (or asks the human facilitator) whether to inject any item from `tick.inject_suggestions` based on simulation dynamics.
3. **Interactive Turn Loop (up to `max_turns_per_tick`):**
   - Active roles take turns responding to the current situation and peer messages.
   - Human players receive prompt context (recent War Room messages + relevant Exit Plan excerpts) and enter their action/message or special commands (`/plan <section>`, `/contract <clause>`, `/note <finding>`, `/next`).
   - Agent roles receive a role-scoped prompt containing:
     - **Identity & Grounding:** For `responsible_roles`, strict Exit Plan RACI + runbook instructions; for `supporting_roles`, `profile`, `objectives`, `instructions` + Exit Plan context.
     - **Public Transcript:** Messages visible to that role in the current and prior ticks (never `orchestrator_only_info`).
     - **Output Schema:** Structured response (`message`, `addressed_to`, `referenced_sections`, `proposed_decision`, `done_for_tick`).
4. **Tick Closeout & Annotation:**
   - Orchestrator analyzes the tick transcript against `orchestrator_only_info` and the Exit Plan's Assumptions Register & Runbook.
   - Appends structured `Finding`, `AssumptionCheck`, and `OutcomeRecord` entries to the `SimulationLogger`.
   - Updates `cif_status` if recovery, degradation, or breach occurred.

### 5.2 Visibility & Prompt Isolation
To preserve realism:
- `orchestrator_only_info` MUST NOT be included in any Role Agent prompt or displayed to Role Players during active play.
- Hidden facts only surface if the Orchestrator reveals them via an inject (e.g., *"CloudPayTech stops answering calls"* or a diagnostic query succeeds).

---

## 6. Persistence Layout (`runs/<run_id>/`)

Each simulation run creates a self-contained directory:
```text
runs/20261203T213500Z_payment-platform-failure/
├── metadata.json               # Scenario ID, Exit Plan & Contract hashes, RoleAssignments
├── state.json                  # Latest SimulationState snapshot (supports resume)
├── simulation_log.jsonl        # Append-only chronological stream of all events
├── findings_and_assumptions.json
├── lessons_learned.md          # Human-readable post-mortem & remedial actions
├── remedial_actions.json       # Machine-readable Exit Plan change backlog
└── toe_evaluation.json         # ToE evaluation matching reference schema
```

---

## 7. LLM Integration Strategy

The `LLMProvider` interface (`llm/base.py`) decouples orchestration and synthesis from any single vendor:
- `generate_text(system_prompt, messages, temperature) -> str`
- `generate_structured(system_prompt, messages, response_model: type[T]) -> T`

Implementations:
- `MockLLMProvider` (`llm/mock.py`): Deterministic, offline-capable provider returning valid schema-compliant responses for automated testing, CI, and demo dry-runs.
- Future providers (Phase 3): `GeminiProvider`, `OpenAIProvider`, `AnthropicProvider` configured via environment variables (`EXIT_SIM_LLM_PROVIDER`, `EXIT_SIM_MODEL`, API key env vars).

---

## 8. Testing & Quality Assurance

- **Schema Validation Tests:** Verify all files in `scenarios/` parse cleanly into `Scenario` and `ToEEvaluation` Pydantic models.
- **Ingestion Tests:** Verify `docs_examples/fictive contract.txt` and `docs_examples/fictive exit plan 2.txt` load and segment into structured sections without error.
- **End-to-End Dry-Run Tests:** Run `SimulationEngine` + `SimulationLogger` + `Synthesizer` using `MockLLMProvider` across a multi-tick scenario, asserting log completeness, finding/assumption/outcome capture, and valid `SynthesisReport` / `ToEEvaluation` output.
