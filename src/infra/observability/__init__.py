"""Observability: one flow per execution (CLI command, HTTP request, outbox task), identified by
an end2end id its caller chooses, with spans, logs and metrics that all carry it.

The SDK and its exporters are set up only here (`setup.py`, an AppContainer Resource); the rest
of the code uses `start_flow` at its edges, `traced` on I/O and `logging.getLogger(__name__)`.
See docs/architecture.md (Observability).
"""
