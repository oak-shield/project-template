import pytest

from src.modules.outbox.application.decorator import TASK_REGISTRY, task


class TestTaskDecorator:
    def test_attaches_task_name(self):
        @task
        async def my_task():
            pass

        expected = f"{__name__}.TestTaskDecorator.test_attaches_task_name.<locals>.my_task"
        assert my_task.task_name == expected
        assert TASK_REGISTRY[expected] is my_task

    def test_bare_decorator_has_no_offset(self):
        @task
        async def bare_task():
            pass

        assert bare_task.run_after_minutes is None

    def test_parametrized_decorator_stores_offset(self):
        @task(run_after_minutes=10)
        async def delayed_task():
            pass

        assert delayed_task.run_after_minutes == 10
        assert delayed_task.task_name.endswith(".delayed_task")

    def test_parametrized_decorator_without_offset(self):
        @task()
        async def parens_task():
            pass

        assert parens_task.run_after_minutes is None

    def test_returns_same_callable(self):
        async def fn() -> None: ...

        assert task(fn) is fn

    def test_duplicate_registration_with_different_fn_raises(self):
        @task
        async def first() -> None: ...

        async def second() -> None: ...

        second.__qualname__ = first.__qualname__
        second.__module__ = first.__module__

        with pytest.raises(ValueError, match="already registered"):
            task(second)
