# Contract Exit Simulator

An interactive, multi-agent simulator for testing contractual exit plans (including DORA-compliant ICT third-party exit strategies). Users step into designated organizational roles while AI agents portray the remaining roles, guided by the organization's **Exit Plan** and **Contract** under an **Orchestrator** that logs interactions, findings, assumptions, and outcomes, and synthesizes **Lessons Learned**, **Remedial Actions**, and a **Test of Effectiveness (ToE) Evaluation**.

## Documentation

- [Functional Specifications & Design Plan](docs/FUNCTIONAL_SPEC.md)
- [Technical Specifications](docs/TECHNICAL_SPEC.md)

## Repository Layout

```text
ExitSimulator/
├── .env.example        # Template for OPENAI_API_KEY secret
├── docs/               # Functional & Technical specifications
├── docs_examples/      # Example contracts and exit plans (TXT & PDF)
├── scenarios/          # Prepared YAML scenarios & reference ToE JSON
├── src/exit_simulator/ # Core Python package
└── tests/              # Automated unit & dry-run tests
```

## Configuration (ChatGPT / OpenAI API)

Copy `.env.example` to `.env` and add your secret API key (`.env` is gitignored):

```bash
cp .env.example .env
# Edit .env and set OPENAI_API_KEY=sk-...
```

## Quick Start

Run commands with `PYTHONPATH=src` (or install editable in a virtual environment with `pip install -e .`):

```bash
# List available scenarios
PYTHONPATH=src python3 -m exit_simulator.cli list-scenarios

# Validate a scenario file against the domain schema
PYTHONPATH=src python3 -m exit_simulator.cli validate-scenario scenarios/payment_platform_failure.yaml

# Inspect extracted Exit Plan knowledge (RACI, triggers, assumptions, PDF support) & role mappings
PYTHONPATH=src python3 -m exit_simulator.cli inspect-plan \
  --exit-plan "docs_examples/fictive exit plan 2.txt" \
  --contract "docs_examples/fictive contract.txt" \
  --scenario scenarios/payment_platform_failure.yaml

# Run an offline dry-run simulation (MockLLMProvider) and synthesize ToE report
PYTHONPATH=src python3 -m exit_simulator.cli simulate \
  --scenario scenarios/payment_platform_failure.yaml \
  --exit-plan "docs_examples/fictive exit plan 2.txt" \
  --contract "docs_examples/fictive contract.txt" \
  --human-role "Exit Manager" \
  --role-map "CIF Owner=Process Owner" \
  --dry-run

# Run interactively with ChatGPT (OPENAI_API_KEY in .env) including role mapping & profile enrichment
PYTHONPATH=src python3 -m exit_simulator.cli simulate \
  --scenario scenarios/payment_platform_failure.yaml \
  --exit-plan "docs_examples/fictive exit plan 2.txt" \
  --contract "docs_examples/fictive contract.txt" \
  --provider openai \
  --interactive

# Run test suite
PYTHONPATH=src python3 -m unittest discover -s tests -v
```
