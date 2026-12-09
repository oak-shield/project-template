from collections.abc import Callable
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from src.infra.database.data_type.parameter_type import T

RepositoryFactory = Callable[[AsyncSession], Any]


class RepositoryRegistry:
    """Maps a repository type to the factory that builds it from a session.

    A factory is usually the repository class itself, or a `functools.partial` of it
    when the repository needs extra dependencies besides the session.
    """

    def __init__(
        self,
        repository_map: dict[type, RepositoryFactory],
        shared_repositories: dict[type, RepositoryFactory] | None = None,
    ):
        self.__repository_map = {**(shared_repositories or {}), **repository_map}

    @property
    def registered_types(self) -> frozenset[type]:
        return frozenset(self.__repository_map)

    def get(self, repository_type: type[T], session: AsyncSession) -> T:
        try:
            factory = self.__repository_map[repository_type]
        except KeyError as error:
            raise ValueError(f"Repository '{repository_type}' not registered") from error
        return factory(session)
