from typing import Annotated, Any

import typer

from src.cli_utils import async_command


def example_cli(container: Any) -> typer.Typer:
    app = typer.Typer()

    @app.command()
    @async_command(container)
    async def create_note(title: Annotated[str, typer.Option(help="Note title")]) -> None:
        use_case = await container.example.create_note()
        result = await use_case.perform(title)
        if result.is_failure():
            typer.echo(f"Error: {result.error}", err=True)
            raise typer.Exit(code=1)
        typer.echo(f"Created note {result.value.id}")

    return app
