"""Command-line interface for the Contract Exit Simulator."""

from pathlib import Path
import click
from rich.console import Console
from rich.table import Table

from exit_simulator.config import SimulatorConfig
from exit_simulator.ingestion.loader import load_contract, load_exit_plan, load_scenario
from exit_simulator.llm.mock import MockLLMProvider
from exit_simulator.orchestration.engine import SimulationEngine
from exit_simulator.synthesis.synthesizer import Synthesizer

console = Console()


@click.group()
def main() -> None:
    """Contract Exit Simulator CLI."""


@main.command("list-scenarios")
@click.option(
    "--scenarios-dir",
    type=click.Path(path_type=Path),
    default=Path("scenarios"),
    show_default=True,
)
def list_scenarios(scenarios_dir: Path) -> None:
    """List available scenario files and their metadata."""
    table = Table(title="Available Exit Simulation Scenarios")
    table.add_column("File", style="cyan")
    table.add_column("ID", style="green")
    table.add_column("Severity", style="yellow")
    table.add_column("Ticks", justify="right")
    table.add_column("Title")

    for path in sorted(scenarios_dir.glob("*.y*ml")):
        scenario = load_scenario(path)
        table.add_row(
            path.name,
            scenario.id,
            scenario.setting_the_scene.severity,
            str(len(scenario.event_timeline)),
            scenario.title,
        )
    console.print(table)


@main.command("validate-scenario")
@click.argument("scenario_path", type=click.Path(exists=True, path_type=Path))
def validate_scenario(scenario_path: Path) -> None:
    """Validate a scenario YAML/JSON file against the domain schema."""
    scenario = load_scenario(scenario_path)
    console.print(
        f"[green]VALID[/green]: '{scenario.title}' (id={scenario.id}, "
        f"ticks={len(scenario.event_timeline)}, roles={len(scenario.all_role_names())})"
    )


@main.command("simulate")
@click.option("--scenario", "scenario_path", required=True, type=click.Path(exists=True, path_type=Path))
@click.option("--exit-plan", "exit_plan_path", required=True, type=click.Path(exists=True, path_type=Path))
@click.option("--contract", "contract_path", required=False, type=click.Path(exists=True, path_type=Path))
@click.option("--human-role", "human_roles", multiple=True, help="Role(s) controlled by the user.")
@click.option("--dry-run", is_flag=True, help="Run non-interactively with MockLLMProvider.")
def simulate(
    scenario_path: Path,
    exit_plan_path: Path,
    contract_path: Path | None,
    human_roles: tuple[str, ...],
    dry_run: bool,
) -> None:
    """Run an exit simulation and synthesize Lessons Learned & ToE evaluation."""
    if not dry_run:
        console.print(
            "[yellow]Interactive LLM mode is scheduled for Phase 3; running with MockLLMProvider.[/yellow]"
        )

    scenario = load_scenario(scenario_path)
    exit_plan = load_exit_plan(exit_plan_path)
    contract = load_contract(contract_path) if contract_path else None

    config = SimulatorConfig()
    engine = SimulationEngine(
        scenario=scenario,
        exit_plan=exit_plan,
        contract=contract,
        human_roles=list(human_roles) if human_roles else ["Exit Manager"],
        llm_provider=MockLLMProvider(),
        config=config,
    )

    state = engine.run_all_ticks()
    report = Synthesizer().synthesize(
        run_id=state.run_id,
        scenario=scenario,
        exit_plan=exit_plan,
        logger=engine.logger,
    )

    console.print(f"[green]Simulation completed[/green]: {report.executive_summary}")
    console.print(f"Artifacts saved to: [cyan]{engine.run_dir}[/cyan]")


if __name__ == "__main__":
    main()
