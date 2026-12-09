from typing import Any

from dependency_injector import containers, providers

from src.infra.database.repository_registry import RepositoryRegistry
from src.modules.example.application.create_note import CreateNote
from src.modules.example.application.list_notes import ListNotes
from src.modules.example.infra.database.repositories.note import (
    NoteReadRepository,
    NoteWriteRepository,
)


class ExampleContainer(containers.DeclarativeContainer):
    uow_provider: providers.Dependency[Any] = providers.Dependency()
    read_session_factory: providers.Dependency[Any] = providers.Dependency()
    shared_repositories = providers.Dependency(instance_of=dict)

    repository_registry = providers.Singleton(
        RepositoryRegistry,
        repository_map={
            NoteWriteRepository: NoteWriteRepository,
        },
        shared_repositories=shared_repositories,
    )

    note_read_repository = providers.Factory(
        NoteReadRepository,
        session_factory=read_session_factory,
    )

    create_note = providers.Factory(
        CreateNote,
        uow=providers.Factory(
            uow_provider,
            repository_registry=repository_registry,
        ),
    )

    list_notes = providers.Factory(
        ListNotes,
        notes=note_read_repository,
    )
