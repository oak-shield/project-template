from collections.abc import Awaitable, Callable

from sqlalchemy.ext.asyncio import AsyncSession

AFTER_COMMIT_CALLBACKS = "after_commit_callbacks"

AfterCommitCallback = Callable[[], Awaitable[None]]


def register_after_commit(session: AsyncSession, callback: AfterCommitCallback) -> None:
    """Schedule `callback` to run after the enclosing UnitOfWork commits successfully.

    Callbacks are discarded on rollback. A failing callback is logged and never
    undoes the commit.
    """
    session.info.setdefault(AFTER_COMMIT_CALLBACKS, []).append(callback)
