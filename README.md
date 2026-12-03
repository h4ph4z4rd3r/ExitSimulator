# Contract Exit Simulator

An interactive, multi-agent simulator for testing contractual exit plans (including DORA-compliant ICT third-party exit strategies). Users step into designated organizational roles while AI agents portray the remaining roles, guided by the organization's **Exit Plan** and **Contract** under an **Orchestrator** that logs interactions, findings, assumptions, and outcomes, and synthesizes **Lessons Learned**, **Remedial Actions**, and a **Test of Effectiveness (ToE) Evaluation**.

## Documentation

- [Functional Specifications & Design Plan](docs/FUNCTIONAL_SPEC.md)
- [Technical Specifications](docs/TECHNICAL_SPEC.md)

## Repository Layout

```text
ExitSimulator/
├── docs/               # Functional & Technical specifications
├── docs_examples/      # Example contracts and exit plans
├── scenarios/          # Prepared YAML scenarios & reference ToE JSON
├── src/exit_simulator/ # Core Python package
└── tests/              # Automated unit & dry-run tests
```

## Quick Start

Run commands with `PYTHONPATH=src` (or install editable in a virtual environment with `pip install -e .`):

```bash
# List available scenarios
PYTHONPATH=src python3 -m exit_simulator.cli list-scenarios

# Validate a scenario file against the domain schema
PYTHONPATH=src python3 -m exit_simulator.cli validate-scenario scenarios/payment_platform_failure.yaml

# Run an offline dry-run simulation (MockLLMProvider) and synthesize ToE report
PYTHONPATH=src python3 -m exit_simulator.cli simulate \
  --scenario scenarios/payment_platform_failure.yaml \
  --exit-plan "docs_examples/fictive exit plan 2.txt" \
  --contract "docs_examples/fictive contract.txt" \
  --human-role "Exit Manager" \
  --dry-run

# Run test suite
PYTHONPATH=src python3 -m unittest discover -s tests -v
```
