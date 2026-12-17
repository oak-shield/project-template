import re
import subprocess
import sys

from harness.rules import Rule
from src.config.settings import Settings
from tests.architecture._harness import PROJECT_ROOT, Violation, assert_no_violations

ENV_EXAMPLE = PROJECT_ROOT / ".env.example"
# Matches `KEY=...` and commented optional entries like `# KEY=...`
KEY_RE = re.compile(r"^\s*#?\s*([A-Z][A-Z0-9_]*)\s*=", re.MULTILINE)


def test_cfg_001_settings_match_env_example() -> None:
    fields = set(Settings.model_fields)
    keys = set(KEY_RE.findall(ENV_EXAMPLE.read_text()))

    violations = [
        Violation(
            rule=Rule.CFG_001,
            key=f"missing:{name}",
            message=f"Settings.{name} is not documented in .env.example",
            location=".env.example",
            fix=_how_to_document(name),
            why=".env.example is the only documentation of the configuration a deploy needs.",
        )
        for name in sorted(fields - keys)
    ] + [
        Violation(
            rule=Rule.CFG_001,
            key=f"unknown:{name}",
            message=f".env.example declares {name}, which is not a Settings field",
            location=".env.example",
            fix=f"remove {name} from .env.example, or add it to Settings in src/config/settings.py.",
            why="stale keys mislead whoever configures an environment.",
        )
        for name in sorted(keys - fields)
    ]
    assert_no_violations(Rule.CFG_001, violations)


def _how_to_document(name: str) -> str:
    field = Settings.model_fields[name]
    if field.is_required():
        return f'required field: add `{name}="FILL_THIS_VALUE"` to .env.example.'
    return (
        f'optional field: add the commented default `# {name}="{field.default}"` to .env.example.'
    )


# Imports every src module in a fresh interpreter where reading configuration raises.
_IMPORT_WITHOUT_CONFIG = """
import importlib, pkgutil, sys
import src.config.settings as settings

def refuse(*args, **kwargs):
    raise RuntimeError("configuration read at import time")

settings.create_settings = refuse
settings.Settings.__init__ = refuse
import src
for info in pkgutil.walk_packages(src.__path__, prefix="src."):
    try:
        importlib.import_module(info.name)
    except RuntimeError as exc:
        print(info.name)
"""


def test_cfg_002_importing_src_does_not_read_configuration() -> None:
    result = subprocess.run(
        [sys.executable, "-c", _IMPORT_WITHOUT_CONFIG],
        cwd=PROJECT_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    violations = [
        Violation(
            rule=Rule.CFG_002,
            key=module,
            message=f"Importing {module} reads configuration (Settings / .env)",
            location=module.replace(".", "/") + ".py",
            fix=(
                "build apps/settings inside a function or under `if __name__ == '__main__'`; "
                "for an ASGI `module:app` target use a lazy module __getattr__ "
                "(see src/main_api.py)."
            ),
            why="tests, CI and tools import modules without a .env; import-time config "
            "makes them pass locally and fail everywhere else.",
        )
        for module in result.stdout.split()
    ]
    assert_no_violations(Rule.CFG_002, violations)
