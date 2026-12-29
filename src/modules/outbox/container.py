from functools import partial

from dependency_injector import containers, providers

from src.infra.database.repository_registry import RepositoryRegistry
from src.infra.database.unit_of_work import UnitOfWork
from src.modules.outbox.application.decorator import TASK_REGISTRY
from src.modules.outbox.application.run_pending_tasks import RunPendingTasks
from src.modules.outbox.application.run_task import RunTask
from src.modules.outbox.infra.database.repositories.task_outbox import TaskOutboxRepository
from src.modules.outbox.infra.transport.queue.dispatcher import QueueDispatcher


class OutboxContainer(containers.DeclarativeContainer):
    uow_provider: providers.Dependency[UnitOfWork] = providers.Dependency()
    queue_url = providers.Dependency(instance_of=str)

    queue_dispatcher = providers.Singleton(QueueDispatcher, queue_url=queue_url)

    # Repositories other modules may register in their UnitOfWork.
    # Exposed as {repository type: factory(session)} for RepositoryRegistry.
    repositories = providers.Dict(
        {
            TaskOutboxRepository: providers.Callable(
                partial, TaskOutboxRepository, dispatcher=queue_dispatcher
            ),
        }
    )

    repository_registry = providers.Singleton(
        RepositoryRegistry, repository_map={}, shared_repositories=repositories
    )

    # Every @task, filled when AppContainer wires the tasks packages (it imports them).
    tasks = providers.Object(TASK_REGISTRY)

    run_task = providers.Factory(
        RunTask,
        uow=providers.Factory(uow_provider, repository_registry=repository_registry),
        tasks=tasks,
    )

    run_pending_tasks = providers.Factory(
        RunPendingTasks,
        uow=providers.Factory(uow_provider, repository_registry=repository_registry),
        run_task=run_task,
    )
