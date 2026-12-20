"""Typer + Rich CLI for Sydrel — The Reliability Layer for AI."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

try:
    import typer
    from rich.console import Console
    from rich.panel import Panel
    from rich.table import Table
except ImportError as exc:  # pragma: no cover
    raise ImportError("CLI dependencies missing. Install with: pip install 'sydrel[cli]'") from exc

from sydrel import __version__
from sydrel.adapters.io import load_dataframe
from sydrel.core.types import GateStatus, TaskType
from sydrel.drift.profile import build_reference_profile
from sydrel.policy.schema import ReliabilityPolicy
from sydrel.sdk.monitor import CheckBundle, Monitor

app = typer.Typer(
    name="sydrel",
    help="Sydrel: The Reliability Layer for AI — drift, quality, policy gating, and incident diagnosis.",
    no_args_is_help=True,
)
console = Console()


def _render_check_table(bundle: CheckBundle) -> None:
    rep = bundle.report
    gate = bundle.gate
    diag = bundle.diagnosis

    color = {"pass": "green", "warn": "yellow", "fail": "red"}[gate.status.value]
    console.print(
        Panel(
            f"[bold {color}]GATE: {gate.status.value.upper()}[/bold {color}] | "
            f"Health Score: [bold]{rep.health_score:.1f}/100[/bold] ({rep.status.value}) | "
            f"Drift: {rep.drift.drift_score:.2f} | Quality Failure: {rep.quality.failure_score:.2f}",
            title=f"Sydrel Check — {rep.model_name} ({rep.model_version})",
            border_style=color,
        )
    )

    if rep.drift.features:
        t = Table(title="Feature Drift Summary", show_header=True)
        t.add_column("Feature", style="cyan")
        t.add_column("Type")
        t.add_column("Statistic", justify="right")
        t.add_column("p-value", justify="right")
        t.add_column("PSI", justify="right")
        t.add_column("Drifted")
        for f in rep.drift.features:
            drifted_str = "[red]YES[/red]" if f.is_drifted else "[green]no[/green]"
            t.add_row(
                f.feature,
                f.dtype,
                f"{f.statistic:.4f}",
                f"{f.p_value:.4f}",
                f"{f.psi:.4f}",
                drifted_str,
            )
        console.print(t)

    if rep.quality.issues:
        qt = Table(title="Data Quality & Schema Issues", show_header=True)
        qt.add_column("Feature", style="magenta")
        qt.add_column("Issue")
        qt.add_column("Severity")
        qt.add_column("Message")
        for issue in rep.quality.issues:
            qt.add_row(issue.feature, issue.issue_type, issue.severity.value, issue.message)
        console.print(qt)

    if gate.failures or gate.warnings:
        for msg in gate.failures:
            console.print(f"[red]FAIL:[/red] {msg}")
        for msg in gate.warnings:
            console.print(f"[yellow]WARN:[/yellow] {msg}")

    if diag.is_incident and diag.primary_cause:
        console.print(
            Panel(
                f"[bold]Primary Cause:[/bold] {diag.primary_cause.category.value} "
                f"(confidence={diag.primary_cause.confidence:.0%})\n"
                f"{diag.primary_cause.summary}\n"
                f"[bold]Recommended Remediation:[/bold] {bundle.remediation_plan.recommended_action.value}",
                title="Incident Diagnosis",
                border_style="yellow",
            )
        )


@app.command()
def version() -> None:
    """Print the installed Sydrel version."""
    console.print(f"sydrel {__version__}")


@app.command()
def init(
    policy_out: Path = typer.Option(
        Path("sydrel.yaml"), "--out", "-o", help="Output policy YAML path."
    ),
    model_name: str = typer.Option("default-model", "--model-name", help="Model name for policy."),
    force: bool = typer.Option(False, "--force", help="Overwrite existing policy file."),
) -> None:
    """Create a starter sydrel.yaml reliability policy file."""
    if policy_out.exists() and not force:
        console.print(
            f"[red]Refusing to overwrite existing {policy_out}. Pass --force to replace.[/red]"
        )
        raise typer.Exit(code=1)

    policy = ReliabilityPolicy(model_name=model_name)
    policy_out.parent.mkdir(parents=True, exist_ok=True)
    policy_out.write_text(policy.to_yaml(), encoding="utf-8")
    console.print(f"[green]Created reliability policy at {policy_out}[/green]")


@app.command()
def profile(
    reference_file: Path = typer.Argument(..., help="Reference dataset (.parquet, .csv, .json)."),
    out: Path = typer.Option(
        Path("reference_profile.json"), "--out", "-o", help="Output profile JSON path."
    ),
    model_name: str = typer.Option("default", "--model-name"),
    model_version: str = typer.Option("v1", "--model-version"),
    target_col: Optional[str] = typer.Option(None, "--target-col"),
    task_type: TaskType = typer.Option(TaskType.CLASSIFICATION, "--task-type"),
) -> None:
    """Build a compact JSON ReferenceProfile from a reference dataset."""
    df = load_dataframe(reference_file)
    prof = build_reference_profile(
        df,
        model_name=model_name,
        model_version=model_version,
        target_column=target_col,
        task_type=task_type,
    )
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(prof.to_json(), encoding="utf-8")
    console.print(
        f"[green]Saved reference profile ({len(prof.features)} features, {prof.row_count} rows) -> {out}[/green]"
    )


@app.command("policy-validate")
def policy_validate(
    policy_file: Path = typer.Argument(..., help="Path to sydrel.yaml policy file."),
) -> None:
    """Validate a declarative sydrel.yaml policy file."""
    try:
        pol = ReliabilityPolicy.from_yaml(policy_file)
    except Exception as exc:
        console.print(f"[red]Invalid policy:[/red] {exc}")
        raise typer.Exit(code=1) from exc
    console.print(
        f"[green]Policy '{pol.name}' (v{pol.version}) is valid ({len(pol.custom_rules)} custom rules).[/green]"
    )


def _extract_columns(
    df,
    pred_col: Optional[str],
    target_col: Optional[str],
    conf_col: Optional[str],
    prob_col: Optional[str],
):
    y_pred = df[pred_col].tolist() if pred_col and pred_col in df.columns else None
    y_true = df[target_col].tolist() if target_col and target_col in df.columns else None
    confs = df[conf_col].tolist() if conf_col and conf_col in df.columns else None
    y_prob = df[prob_col].tolist() if prob_col and prob_col in df.columns else None
    return y_pred, y_true, confs, y_prob


@app.command()
def check(
    current_file: Path = typer.Argument(
        ..., help="Current production batch (.parquet, .csv, .json)."
    ),
    reference: Path = typer.Option(
        ..., "--reference", "-r", help="Reference dataset or ReferenceProfile JSON."
    ),
    policy: Optional[Path] = typer.Option(
        None, "--policy", "-p", help="Optional sydrel.yaml policy file."
    ),
    pred_col: Optional[str] = typer.Option(
        None, "--pred-col", help="Prediction column name in current batch."
    ),
    target_col: Optional[str] = typer.Option(
        None, "--target-col", help="Ground-truth column name in current batch."
    ),
    conf_col: Optional[str] = typer.Option(
        None, "--conf-col", help="Confidence column name in current batch."
    ),
    prob_col: Optional[str] = typer.Option(
        None, "--prob-col", help="Positive-class probability column name."
    ),
    output_format: str = typer.Option(
        "table", "--format", "-f", help="Output format: table | json | markdown"
    ),
    strict: bool = typer.Option(
        False, "--strict", help="Fail gate on warnings as well as failures."
    ),
    out_file: Optional[Path] = typer.Option(
        None, "--out-file", help="Optional file path to write report output."
    ),
) -> None:
    """Run quality, drift, performance, and policy gate checks on a batch."""
    monitor = Monitor.from_files(reference, policy_path=policy)
    df_cur = load_dataframe(current_file)
    y_pred, y_true, confs, y_prob = _extract_columns(
        df_cur, pred_col, target_col, conf_col, prob_col
    )

    bundle = monitor.check(
        df_cur,
        y_pred=y_pred,
        y_true=y_true,
        confidences=confs,
        y_prob=y_prob,
        strict_warnings=strict,
    )

    if output_format == "json":
        rendered = bundle.model_dump_json(indent=2)
        typer.echo(rendered)
    elif output_format == "markdown":
        rendered = bundle.gate.to_markdown()
        typer.echo(rendered)
    else:
        rendered = bundle.gate.to_markdown()
        _render_check_table(bundle)

    if out_file is not None:
        out_file.parent.mkdir(parents=True, exist_ok=True)
        out_file.write_text(rendered, encoding="utf-8")

    if bundle.gate.status == GateStatus.FAIL:
        raise typer.Exit(code=bundle.gate.exit_code)


@app.command()
def diagnose(
    current_file: Path = typer.Argument(
        ..., help="Current production batch (.parquet, .csv, .json)."
    ),
    reference: Path = typer.Option(
        ..., "--reference", "-r", help="Reference dataset or ReferenceProfile JSON."
    ),
    policy: Optional[Path] = typer.Option(
        None, "--policy", "-p", help="Optional sydrel.yaml policy file."
    ),
    pred_col: Optional[str] = typer.Option(None, "--pred-col"),
    target_col: Optional[str] = typer.Option(None, "--target-col"),
    conf_col: Optional[str] = typer.Option(None, "--conf-col"),
    output_format: str = typer.Option(
        "table", "--format", "-f", help="Output format: table | json"
    ),
) -> None:
    """Run evidence-based incident diagnosis and generate a safe remediation plan."""
    monitor = Monitor.from_files(reference, policy_path=policy)
    df_cur = load_dataframe(current_file)
    y_pred, y_true, confs, _ = _extract_columns(df_cur, pred_col, target_col, conf_col, None)
    bundle = monitor.check(df_cur, y_pred=y_pred, y_true=y_true, confidences=confs)

    if output_format == "json":
        typer.echo(bundle.diagnosis.model_dump_json(indent=2))
        return

    diag = bundle.diagnosis
    console.print(Panel(diag.narrative, title="Sydrel Incident Diagnosis", border_style="cyan"))
    for idx, hyp in enumerate(diag.hypotheses, 1):
        console.print(
            f"\n[bold]{idx}. {hyp.category.value}[/bold] "
            f"(confidence={hyp.confidence:.0%}, severity={hyp.severity.value})"
        )
        console.print(f"   {hyp.summary}")
        for ev in hyp.evidence:
            console.print(f"   - [{ev.signal}] {ev.detail}")
        if hyp.recommended_actions:
            console.print("   [green]Actions:[/green] " + "; ".join(hyp.recommended_actions))

    console.print(
        Panel(
            f"Recommended Action: [bold]{bundle.remediation_plan.recommended_action.value}[/bold]\n"
            f"Requires Approval: {bundle.remediation_plan.requires_approval}\n"
            f"Rationale: {bundle.remediation_plan.rationale}",
            title="Safe Remediation Plan",
            border_style="green",
        )
    )


@app.command()
def serve(
    host: str = typer.Option("127.0.0.1", "--host", help="Bind host."),
    port: int = typer.Option(8000, "--port", help="Bind port."),
    reload: bool = typer.Option(False, "--reload", help="Enable auto-reload (development only)."),
) -> None:
    """Launch the optional FastAPI server (requires sydrel server extra)."""
    try:
        import uvicorn

        from sydrel.server.app import create_app  # noqa: F401
    except ImportError as exc:
        console.print(
            "[red]Server dependencies not installed.[/red] Install with: pip install 'sydrel\\[server]'"
        )
        raise typer.Exit(code=1) from exc

    uvicorn.run("sydrel.server.app:create_app", factory=True, host=host, port=port, reload=reload)


def main() -> None:
    app()


if __name__ == "__main__":
    main()
