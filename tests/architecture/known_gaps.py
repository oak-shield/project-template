"""Known, accepted violations of architecture rules (explicit technical debt).

Format: {rule id: {violation key: "why it is accepted / when it will be fixed"}}.
An entry that no longer matches a real violation makes the test fail, so this list
can only shrink. Never add an entry to silence a new violation: fix the code instead,
unless a human explicitly accepts the debt.
"""

KNOWN_GAPS: dict[str, dict[str, str]] = {}
