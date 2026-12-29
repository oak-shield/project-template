import asyncio
from typing import Annotated, Any

import typer

from src.cli_utils import async_command
from src.modules.outbox.presentation.presenters.run import RunPresenter
from src.types.errors import ApplicationError


def outbox_cli(container: Any) -> typer.Typer:
    app = typer.Typer()

    @app.command()
    @async_command(container)
    async def run(
        watch: Annotated[
            bool,
            typer.Option("--watch", help="Keep draining, every --interval seconds, until stopped."),
        ] = False,
        interval: Annotated[
            float, typer.Option(min=0, help="Seconds between drains with --watch.")
        ] = 5.0,
        limit: Annotated[
            int | None, typer.Option(min=1, help="Run at most this many tasks per drain.")
        ] = None,
    ) -> None:
        """Run the due outbox tasks until none is left (each at most once per drain)."""
        presenter = RunPresenter()
        while True:
            use_case = await container.outbox.run_pending_tasks()
            try:
                drained = (await use_case.perform(limit=limit)).unwrap()
            except ApplicationError as exc:
                presenter.unexpected(exc)
                if not watch:
                    raise typer.Exit(1) from exc
            else:
                presenter.ran(drained)
                if not watch and drained.failed:
                    raise typer.Exit(1)
            if not watch:
                return
            await asyncio.sleep(interval)

    return app
