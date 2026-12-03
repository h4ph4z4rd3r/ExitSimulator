"""Command-line interface for the Contract Exit Simulator."""

from pathlib import Path
from typing import Any
import click
from rich.console import Console
from rich.panel import Panel
from rich.prompt import Confirm, Prompt
from rich.table import Table

from exit_simulator.config import SimulatorConfig
from exit_simulator.ingestion.loader import load_contract, load_exit_plan, load_scenario
from exit_simulator.llm import create_llm_provider
from exit_simulator.models.exit_plan import ContractDocument, ExitPlanDocument
from exit_simulator.models.scenario import EventTick, Scenario
from exit_simulator.models.simulation import InteractionMessage
from exit_simulator.orchestration.engine import SimulationEngine, suggest_plan_to_scenario_mappings
from exit_simulator.synthesis.synthesizer import Synthesizer

console = Console()


def _parse_key_value_options(items: tuple[str, ...]) -> dict[str, str]:
    parsed: dict[str, str] = {}
    for item in items:
        if "=" not in item:
            raise click.BadParameter(f"Expected 'KEY=VALUE' format, got: {item}")
        key, value = item.split("=", 1)
        parsed[key.strip()] = value.strip()
    return parsed


def _interactive_role_setup(
    exit_plan: ExitPlanDocument,
    scenario: Scenario,
    config: SimulatorConfig,
) -> tuple[dict[str, str], list[str], dict[str, dict[str, Any]]]:
    """Guide the user to map Exit Plan roles to scenario roles, pick human roles, and enrich profiles."""
    mappings = suggest_plan_to_scenario_mappings(exit_plan, scenario, config)
    plan_roles = exit_plan.discover_role_names()
    scenario_roles = scenario.all_role_names()

    if plan_roles:
        console.print("\n[bold cyan]Step 1: Exit Plan -> Scenario Role Mapping[/bold cyan]")
        table = Table(title="Suggested Role Mappings")
        table.add_column("Exit Plan Role", style="cyan")
        table.add_column("Scenario Role", style="green")
        for pr in plan_roles:
            table.add_row(pr, mappings.get(pr, "[dim](unmapped)[/dim]"))
        console.print(table)
        console.print(f"Available scenario roles: {', '.join(scenario_roles)}")

        if Confirm.ask("Customize any Exit Plan -> Scenario role mapping?", default=False):
            for pr in plan_roles:
                current = mappings.get(pr, "")
                choice = Prompt.ask(
                    f"Map Exit Plan role '{pr}' to scenario role (blank to leave unmapped)",
                    default=current,
                ).strip()
                if choice:
                    mappings[pr] = choice
                else:
                    mappings.pop(pr, None)

    console.print("\n[bold cyan]Step 2: Participant vs. AI Agent Role Selection[/bold cyan]")
    for idx, role in enumerate(scenario_roles, start=1):
        console.print(f"  {idx}. {role}")
    raw_human = Prompt.ask(
        "Enter comma-separated role name(s) for human participant(s)",
        default="Exit Manager" if "Exit Manager" in scenario_roles else scenario_roles[0],
    )
    human_roles = [r.strip() for r in raw_human.split(",") if r.strip()]

    enrichments: dict[str, dict[str, Any]] = {}
    console.print("\n[bold cyan]Step 3: Character Profile Enrichment (Optional)[/bold cyan]")
    if Confirm.ask("Add or override character profile notes for any role?", default=False):
        for role in scenario_roles:
            note = Prompt.ask(
                f"Character profile / behavioral enrichment for '{role}' (blank to keep scenario default)",
                default="",
            ).strip()
            if note:
                enrichments[role] = {"profile": note}

    return mappings, human_roles, enrichments


def _make_interactive_human_callback(
    exit_plan: ExitPlanDocument,
    contract: ContractDocument | None,
):
    """Return a War Room callback letting human players inspect plan/contract or submit actions."""

    def _callback(role_name: str, tick: EventTick, messages: list[InteractionMessage]) -> str:
        console.print(
            Panel(
                f"[bold]{tick.label}[/bold]\n{tick.public_info}",
                title=f"War Room Turn — Acting as {role_name}",
                border_style="cyan",
            )
        )
        console.print(
            "[dim]Commands: '/plan <keyword>', '/contract <keyword>', or type your response.[/dim]"
        )
        while True:
            entry = Prompt.ask(f"[{role_name}]").strip()
            if entry.startswith("/plan "):
                kw = entry[6:].strip()
                matches = exit_plan.find_sections(kw)
                if not matches:
                    console.print(f"[yellow]No Exit Plan sections matching '{kw}'.[/yellow]")
                else:
                    for heading, body in list(matches.items())[:3]:
                        console.print(Panel(body[:800], title=heading, border_style="blue"))
                continue
            if entry.startswith("/contract "):
                kw = entry[10:].strip()
                if not contract:
                    console.print("[yellow]No contract loaded.[/yellow]")
                else:
                    clauses = contract.find_clauses(kw)
                    if not clauses:
                        console.print(f"[yellow]No contract clauses matching '{kw}'.[/yellow]")
                    else:
                        for c in clauses[:3]:
                            console.print(Panel(c.text, title=f"{c.clause_id} {c.title}", border_style="magenta"))
                continue
            return entry or f"[{role_name}] Reviewing situation and aligning with Exit Plan."

    return _callback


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


@main.command("inspect-plan")
@click.option("--exit-plan", "exit_plan_path", required=True, type=click.Path(exists=True, path_type=Path))
@click.option("--contract", "contract_path", required=False, type=click.Path(exists=True, path_type=Path))
@click.option("--scenario", "scenario_path", required=False, type=click.Path(exists=True, path_type=Path))
@click.option("--use-llm", is_flag=True, help="Enrich extraction via configured LLM provider (e.g. OpenAI).")
@click.option("--provider", default="mock", show_default=True, type=click.Choice(["mock", "openai"]))
def inspect_plan(
    exit_plan_path: Path,
    contract_path: Path | None,
    scenario_path: Path | None,
    use_llm: bool,
    provider: str,
) -> None:
    """Inspect extracted Exit Plan structure, RACI, triggers, assumptions, and role mappings."""
    config = SimulatorConfig(llm_provider=provider)
    llm = create_llm_provider(config) if use_llm else None
    plan = load_exit_plan(exit_plan_path, llm_provider=llm, use_llm=use_llm)

    cif_tol = (
        f"{plan.cif_profile.impact_tolerance_hours}h"
        if plan.cif_profile and plan.cif_profile.impact_tolerance_hours is not None
        else "n/a"
    )
    console.print(
        Panel(
            f"[bold]{plan.title}[/bold]\n"
            f"Language: [cyan]{plan.language}[/cyan] | Sections: {len(plan.sections)} | "
            f"CIF Tolerance: [yellow]{cif_tol}[/yellow] | Extraction: {plan.extraction_method}",
            title="Exit Plan Summary",
        )
    )

    if plan.triggers:
        trig_table = Table(title=f"Exit Triggers ({len(plan.triggers)})")
        trig_table.add_column("Trigger", style="cyan")
        trig_table.add_column("Threshold")
        trig_table.add_column("Detected By", style="green")
        for t in plan.triggers:
            trig_table.add_row(t.name, t.threshold or "-", t.detected_by or "-")
        console.print(trig_table)

    if plan.assumptions:
        assump_table = Table(title=f"Assumptions Register ({len(plan.assumptions)})")
        assump_table.add_column("ID", style="cyan")
        assump_table.add_column("Statement")
        assump_table.add_column("Scenarios", style="yellow")
        assump_table.add_column("Fallback")
        for a in plan.assumptions:
            assump_table.add_row(
                a.assumption_id or "-",
                a.statement,
                a.applicable_scenarios or "-",
                a.fallback_action or "-",
            )
        console.print(assump_table)

    if plan.raci_matrix:
        raci_table = Table(title=f"RACI Matrix ({len(plan.raci_matrix)} activities)")
        raci_table.add_column("Activity", style="cyan")
        raci_table.add_column("Assignments")
        for row in plan.raci_matrix:
            summary = ", ".join(f"{role}={code}" for role, code in row.assignments.items())
            raci_table.add_row(row.activity, summary)
        console.print(raci_table)

    if scenario_path:
        scenario = load_scenario(scenario_path)
        mappings = suggest_plan_to_scenario_mappings(plan, scenario, config)
        map_table = Table(title=f"Exit Plan -> Scenario Role Mapping ({scenario.id})")
        map_table.add_column("Exit Plan Role", style="cyan")
        map_table.add_column("Mapped Scenario Role", style="green")
        for plan_role in plan.discover_role_names():
            map_table.add_row(plan_role, mappings.get(plan_role, "[dim](unmapped)[/dim]"))
        console.print(map_table)

    if contract_path:
        contract = load_contract(contract_path)
        clause_table = Table(title=f"Contract Subclauses ({len(contract.structured_clauses)})")
        clause_table.add_column("Clause", style="cyan")
        clause_table.add_column("Title")
        clause_table.add_column("Cross-Ref", style="yellow")
        for c in contract.structured_clauses[:15]:
            clause_table.add_row(c.clause_id, c.title, c.referenced_clause or "-")
        console.print(clause_table)


@main.command("simulate")
@click.option("--scenario", "scenario_path", required=True, type=click.Path(exists=True, path_type=Path))
@click.option("--exit-plan", "exit_plan_path", required=True, type=click.Path(exists=True, path_type=Path))
@click.option("--contract", "contract_path", required=False, type=click.Path(exists=True, path_type=Path))
@click.option("--human-role", "human_roles", multiple=True, help="Role(s) controlled by the user.")
@click.option("--role-map", "role_maps", multiple=True, help="Map 'ExitPlanRole=ScenarioRole'.")
@click.option("--role-profile", "role_profiles", multiple=True, help="Enrich 'Role=Character profile'.")
@click.option("--provider", default="mock", show_default=True, type=click.Choice(["mock", "openai"]))
@click.option("--model", default="gpt-4o-mini", show_default=True, help="Model name when using OpenAI.")
@click.option("--use-llm-parse", is_flag=True, help="Also enrich Exit Plan parsing via the LLM provider.")
@click.option("--interactive", is_flag=True, help="Interactive role mapping, selection, and War Room play.")
@click.option("--dry-run", is_flag=True, help="Run non-interactively with MockLLMProvider.")
def simulate(
    scenario_path: Path,
    exit_plan_path: Path,
    contract_path: Path | None,
    human_roles: tuple[str, ...],
    role_maps: tuple[str, ...],
    role_profiles: tuple[str, ...],
    provider: str,
    model: str,
    use_llm_parse: bool,
    interactive: bool,
    dry_run: bool,
) -> None:
    """Run an exit simulation and synthesize Lessons Learned & ToE evaluation."""
    effective_provider = "mock" if dry_run else provider
    config = SimulatorConfig(llm_provider=effective_provider, llm_model=model)
    llm = create_llm_provider(config)

    scenario = load_scenario(scenario_path)
    exit_plan = load_exit_plan(exit_plan_path, llm_provider=llm, use_llm=use_llm_parse)
    contract = load_contract(contract_path) if contract_path else None

    explicit_mappings = _parse_key_value_options(role_maps)
    profile_map = _parse_key_value_options(role_profiles)
    enrichments: dict[str, dict[str, Any]] = {
        role: {"profile": text} for role, text in profile_map.items()
    }
    selected_human_roles = list(human_roles) if human_roles else ["Exit Manager"]

    if interactive and not dry_run:
        interactive_mappings, interactive_humans, interactive_enrichments = _interactive_role_setup(
            exit_plan, scenario, config
        )
        interactive_mappings.update(explicit_mappings)
        explicit_mappings = interactive_mappings
        selected_human_roles = interactive_humans
        enrichments.update(interactive_enrichments)

    engine = SimulationEngine(
        scenario=scenario,
        exit_plan=exit_plan,
        contract=contract,
        human_roles=selected_human_roles,
        llm_provider=llm,
        config=config,
        role_mappings=explicit_mappings,
        role_enrichments=enrichments,
    )

    callback = (
        _make_interactive_human_callback(exit_plan, contract)
        if interactive and not dry_run
        else None
    )
    state = engine.run_all_ticks(human_callback=callback)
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
