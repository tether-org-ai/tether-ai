"""`tether dev`: contributor tools."""

import json
from pathlib import Path
from typing import Annotated

import typer

from tether.domain.uir import UIR_VERSION, UIRSession

app = typer.Typer(help="Contributor tools.", no_args_is_help=True)

SCHEMA_PATH = Path("schemas") / f"uir-{UIR_VERSION}.json"


def uir_schema_text() -> str:
    schema = UIRSession.model_json_schema()
    schema["$schema"] = "https://json-schema.org/draft/2020-12/schema"
    schema["$id"] = f"https://tether-org-ai.github.io/tether-ai/schemas/uir-{UIR_VERSION}.json"
    return json.dumps(schema, indent=2, sort_keys=True) + "\n"


@app.command("export-schema")
def export_schema(
    path: Annotated[Path, typer.Option(help="Where to write the schema.")] = SCHEMA_PATH,
    check: Annotated[
        bool, typer.Option("--check", help="Fail if the file is missing or stale; write nothing.")
    ] = False,
) -> None:
    """Write the UIR JSON Schema generated from the models."""
    text = uir_schema_text()
    if check:
        if not path.is_file() or path.read_text(encoding="utf-8") != text:
            typer.secho(
                f"{path} is stale: run `tether dev export-schema` and commit it.", fg=typer.colors.RED, err=True
            )
            raise typer.Exit(1)
        typer.echo(f"{path} is up to date")
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    typer.echo(f"wrote {path}")
