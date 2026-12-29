from typing import Annotated

import typer

from src.appcontainer import AppContainer
from src.cli_utils import remember_end2end_id
from src.config.settings import create_settings
from src.infra.observability.logging import configure_logging
from src.modules.example.presentation.cli import example_cli
from src.modules.outbox.presentation.cli import outbox_cli


def create_cli(env_file: str = ".env", container: AppContainer | None = None) -> typer.Typer:
    if container is None:
        settings = create_settings(env_file)
        configure_logging(settings.LOG_LEVEL, settings.LOG_FORMAT)
        container = AppContainer()
        container.config.override(settings)

    cli = typer.Typer()

    @cli.callback()
    def main(
        ctx: typer.Context,
        end2end_id: Annotated[
            str | None,
            typer.Option(
                "--end2end-id",
                envvar="END2END_ID",
                help="Id of this execution in every log line and span. Default: a new one.",
            ),
        ] = None,
    ) -> None:
        remember_end2end_id(ctx, end2end_id)

    cli.add_typer(example_cli(container), name="example")
    cli.add_typer(outbox_cli(container), name="outbox")

    return cli


# Build the CLI only when executed: importing this module must not read configuration.
if __name__ == "__main__":
    create_cli()()
