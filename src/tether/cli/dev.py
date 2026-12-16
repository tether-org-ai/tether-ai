"""`tether dev`: contributor tools."""

import json
from pathlib import Path
from typing import Annotated

import typer

from tether.domain.uir import UIR_VERSION, UIRSession

app = typer.Typer(help="Contributor tools.", no_args_is_help=True)

SCHEMA_PATH = Path("schemas") / f"uir-{UIR_VERSION}.json"
OPENAPI_PATH = Path("web") / "openapi.json"
OPENAPI_VERSION = "0.0.0"


def uir_schema_text() -> str:
    schema = UIRSession.model_json_schema()
    schema["$schema"] = "https://json-schema.org/draft/2020-12/schema"
    schema["$id"] = f"https://tether-org-ai.github.io/tether-ai/schemas/uir-{UIR_VERSION}.json"
    return json.dumps(schema, indent=2, sort_keys=True) + "\n"


def write_or_check(path: Path, text: str, command: str, *, check: bool) -> None:
    """Write `text` to `path`, or with `check` only compare: exit 1 (and write nothing) when the file is not the same."""
    if check:
        if not path.is_file() or path.read_text(encoding="utf-8") != text:
            typer.secho(f"{path} is stale: run `tether dev {command}` and commit it.", fg=typer.colors.RED, err=True)
            raise typer.Exit(1)
        typer.echo(f"{path} is up to date")
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    typer.echo(f"wrote {path}")


@app.command("export-schema")
def export_schema(
    path: Annotated[Path, typer.Option(help="Where to write the schema.")] = SCHEMA_PATH,
    check: Annotated[
        bool, typer.Option("--check", help="Fail if the file is missing or stale; write nothing.")
    ] = False,
) -> None:
    """Write the UIR JSON Schema generated from the models."""
    write_or_check(path, uir_schema_text(), "export-schema", check=check)


def openapi_text() -> str:
    """The HTTP API's OpenAPI document, the contract the web app's typed client is generated from.

    The app's own version is replaced by a fixed one: it changes with every release, and a release must not make the
    committed copy stale. Building the app starts nothing and reads no data folder."""
    from tether.api.app import create_app

    document = create_app(web_dist=None, start_background=False).openapi()
    document["info"]["version"] = OPENAPI_VERSION
    return json.dumps(document, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


@app.command("export-openapi")
def export_openapi(
    path: Annotated[Path, typer.Option(help="Where to write the OpenAPI document.")] = OPENAPI_PATH,
    check: Annotated[
        bool, typer.Option("--check", help="Fail if the file is missing or stale; write nothing.")
    ] = False,
) -> None:
    """Write the HTTP API's OpenAPI document, which the web app's typed client is generated from."""
    write_or_check(path, openapi_text(), "export-openapi", check=check)


@app.command("scrub")
def scrub(
    source: Annotated[
        Path, typer.Argument(exists=True, file_okay=False, help="A real agent folder to read (never changed).")
    ],
    target: Annotated[Path, typer.Argument(help="Where to write the scrubbed copy (must be empty or missing).")],
    home: Annotated[
        Path | None, typer.Option(help="The real home folder whose name must not survive (default: yours).")
    ] = None,
    keep_word: Annotated[
        list[str] | None, typer.Option("--keep-word", help="Extra words that may stay in database key names.")
    ] = None,
    keep_failed: Annotated[
        bool, typer.Option("--keep-failed", help="Debugging: leave the output in place even if it is not clean.")
    ] = False,
    also: Annotated[
        list[str] | None, typer.Option(help="Extra words that must not survive (project or company names).")
    ] = None,
) -> None:
    """Anonymise an agent folder into a fixture folder, then fail if anything private is left."""
    from tether.devtools.scrub_text import TextScrubber
    from tether.devtools.scrub_tree import scrub_tree

    scrubber = TextScrubber(home=str(home or Path.home()))
    try:
        result = scrub_tree(source, target, scrubber, also, frozenset(keep_word or []), keep_failed)
    except FileExistsError as exc:
        typer.secho(str(exc), fg=typer.colors.RED, err=True)
        raise typer.Exit(2) from exc
    typer.echo(f"copied {len(result.copied)} files, skipped {len(result.skipped)}")
    for line in result.skipped:
        typer.echo(f"  skipped {line}")
    for name, sql in result.sqlite.items():
        if sql.zeroed_blobs:
            typer.secho(f"  {name}: binary columns were zeroed: {sql.zeroed_blobs}", fg=typer.colors.YELLOW)
    if result.leftovers:
        typer.secho(
            "The scrubbed copy still holds private data" + ("" if keep_failed else " and was removed") + ":",
            fg=typer.colors.RED,
            err=True,
        )
        for line in result.leftovers[:40]:
            typer.secho(f"  {line}", err=True)
        raise typer.Exit(1)
    typer.secho(f"clean: {target}", fg=typer.colors.GREEN)
