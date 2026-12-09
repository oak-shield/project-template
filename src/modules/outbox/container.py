from functools import partial

from dependency_injector import containers, providers

from src.modules.outbox.infra.database.repositories.task_outbox import TaskOutboxRepository
from src.modules.outbox.infra.transport.queue.dispatcher import QueueDispatcher


class OutboxContainer(containers.DeclarativeContainer):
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
