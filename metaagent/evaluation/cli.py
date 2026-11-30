"""Local diagnostics for completed or partial workflow runs."""

from __future__ import annotations

from pathlib import Path

import click

from metaagent._cli_shared import StyledGroup
@click.group(cls=StyledGroup)
def evaluation():
    """Inspect workflow artifacts and observed attrition."""


@evaluation.command("diagnose")
@click.option("--manifest", "manifest_path", required=True, type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option("--output", type=click.Path(dir_okay=False, path_type=Path), default=None)
@click.option("--json", "json_output", is_flag=True, help="Emit the structured observed-attrition report.")
def diagnose(manifest_path, output, json_output):
    """Inspect existing workflow artifacts without models, network or gold data."""
    import json
    from .diagnostics import diagnose_workflow
    try:
        result = diagnose_workflow(manifest_path)
        encoded = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
        if output:
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_text(encoded, encoding="utf-8")
    except (OSError, ValueError, TypeError) as exc:
        raise click.ClickException(str(exc)) from exc
    if json_output or output is None:
        click.echo(encoded, nl=False)
    else:
        click.echo(str(output))
