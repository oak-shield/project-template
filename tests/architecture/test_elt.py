"""ARCH-ELT-*: a partner module (ROLE = "partner") only Extracts and Loads (docs/architecture.md).

ELT-001: every model of a partner module is an ingestion record (IngestionRecord: a file, an API
         call or batch) or raw data (RawRecord), never derived; raw data has a foreign key to an
         ingestion record of the same module (provenance).
ELT-002: raw data is append-only: its repositories inherit AppendOnlyWriteRepository and have no
         update/delete (a partner's correction arrives as a new ingestion).
Types are not checked here: raw data keeps the types the partner delivers, which only the
partner's contract says (guide + tests against approved fixtures).
"""

import typing

from harness.rules import Rule
from src.infra.database.models.elt import IngestionRecord, RawRecord
from src.infra.database.repositories.write import AppendOnlyWriteRepository, BaseWriteRepository
from tests.architecture._harness import (
    Violation,
    assert_no_violations,
    classes_in,
    location_of,
    models_by_module,
    module_names,
    module_role,
)


def _partner_modules() -> list[str]:
    return [m for m in module_names() if module_role(m) == "partner"]


def test_elt_001_partner_models_are_ingestion_or_raw_with_provenance() -> None:
    violations = []
    models = models_by_module()
    for module in _partner_modules():
        ingestion_tables = {
            m.__table__.name for m in models[module] if issubclass(m, IngestionRecord)
        }
        for model in models[module]:
            kinds = [k.__name__ for k in (IngestionRecord, RawRecord) if issubclass(model, k)]
            if len(kinds) != 1:
                violations.append(
                    Violation(
                        rule=Rule.ELT_001,
                        key=f"kind:{module}.{model.__name__}",
                        message=f"{model.__name__} must be exactly one of IngestionRecord or "
                        f"RawRecord (is: {kinds or 'neither'})",
                        location=location_of(model),
                        fix="inherit IngestionRecord (a file, an API call or batch) or RawRecord "
                        "(data as received) from src/infra/database/models/elt.py. Derived or "
                        "cleaned data belongs to an application module (Transform).",
                        why="a partner module only extracts and loads; transforming there hides "
                        "the raw data the Transform step must start from.",
                    )
                )
            if (
                issubclass(model, RawRecord)
                and not {fk.column.table.name for fk in model.__table__.foreign_keys}
                & ingestion_tables
            ):
                violations.append(
                    Violation(
                        rule=Rule.ELT_001,
                        key=f"provenance:{module}.{model.__name__}",
                        message=f"raw {model.__name__} has no foreign key to an ingestion record",
                        location=location_of(model),
                        fix="add a foreign key to the IngestionRecord it came from (e.g. file_id "
                        "-> <m>_file.id; an API batch for API data).",
                        why="provenance: which file or call each raw row came from, so an "
                        "ingestion can be traced, compared and reprocessed.",
                    )
                )
    assert_no_violations(Rule.ELT_001, violations)


def _model_of(repo: type) -> type | None:
    for klass in repo.__mro__:
        for base in getattr(klass, "__orig_bases__", ()):
            if typing.get_origin(base) in (AppendOnlyWriteRepository, BaseWriteRepository):
                args = typing.get_args(base)
                if args and isinstance(args[0], type):
                    return args[0]
    return None


def test_elt_002_raw_data_is_append_only() -> None:
    violations = [
        Violation(
            rule=Rule.ELT_002,
            key=f"{module}.{repo.__name__}",
            message=f"{repo.__name__} writes raw data but can update or delete it",
            location=location_of(repo),
            fix="inherit AppendOnlyWriteRepository (create/add_all only) instead of "
            "BaseWriteRepository. A partner's correction is a new ingestion, handled by the "
            "Transform step.",
            why="raw data is the record of what the partner said and when; editing it in place "
            "loses that history.",
        )
        for module in _partner_modules()
        for repo in classes_in(f"src.modules.{module}.infra.database.repositories")
        if (model := _model_of(repo)) is not None
        and issubclass(model, RawRecord)
        and any(hasattr(repo, name) for name in ("update", "delete", "soft_delete"))
    ]
    assert_no_violations(Rule.ELT_002, violations)
