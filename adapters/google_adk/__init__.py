"""Parse INFINI v1 documents and bind explicit local actions to Google ADK."""

from __future__ import annotations

from typing import ClassVar

from infini.parse import Loopfile, ParseError, parse


class ValidationError(ParseError):
    """Loopfile validation failed. Locations are available in .errors."""


class GoogleADKAdapter:
    """Keep parsing available without a model, credentials or the ADK extra."""

    name = "google_adk"
    spec = "LOOPFILE-1.0"
    type = "execution"
    description = "Loopfile parser and local workflow builder for Google ADK."
    min_engine_version = "2.17.1"
    tools: ClassVar[list[str]] = []
    agent_roles: ClassVar[dict[str, str]] = {}
    trace_extensions: ClassVar[dict[str, dict]] = {}
    delegates: ClassVar[dict[str, str]] = {}

    def parse(self, loopfile_yaml: str) -> Loopfile:
        """Use INFINI's packaged schema and keep the original mapping order."""
        try:
            return parse(loopfile_yaml)
        except ParseError as exc:
            errors = exc.errors or [{"path": [], "message": str(exc)}]
            raise ValidationError(str(exc), errors=errors) from exc

    def bind(self, loopfile: Loopfile, handlers):
        """Build an ADK workflow without running any actions."""
        from .workflow import build_workflow

        return build_workflow(loopfile, handlers)


ADAPTER = GoogleADKAdapter
