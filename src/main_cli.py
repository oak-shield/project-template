import typer

from src.appcontainer import AppContainer
from src.cli_utils import configure_logging
from src.config.settings import create_settings
from src.modules.example.presentation.cli import example_cli


def create_cli(env_file: str = ".env", container: AppContainer | None = None) -> typer.Typer:
    if container is None:
        settings = create_settings(env_file)
        container = AppContainer()
        configure_logging(settings.LOG_LEVEL)
        container.config.override(settings)

    cli = typer.Typer()
    cli.add_typer(example_cli(container), name="example")
    cli.container = container

    return cli


# Build the CLI only when executed: importing this module must not read configuration.
if __name__ == "__main__":
    create_cli()()
