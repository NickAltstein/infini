"""Compile text-producing Loopfile steps into Claude Agent SDK requests."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import TYPE_CHECKING, ClassVar

from infini.parse import Loopfile, parse
from jsonschema import Draft202012Validator

if TYPE_CHECKING:
    from claude_agent_sdk import ClaudeAgentOptions, ResultMessage


@dataclass(frozen=True)
class ArtifactRequest:
    """A single structured response. Artifact names are opaque keys, never paths."""

    model: str
    prompt: str
    outputs: tuple[str, ...]

    def _schema(self) -> dict:
        return {
            "type": "object",
            "properties": {name: {"type": "string"} for name in self.outputs},
            "required": list(self.outputs),
            "additionalProperties": False,
        }

    def options(self) -> ClaudeAgentOptions:
        """Build fresh SDK options without opening a session."""
        from claude_agent_sdk import ClaudeAgentOptions

        return ClaudeAgentOptions(
            model=self.model,
            tools=[],
            setting_sources=[],
            permission_mode="dontAsk",
            output_format={"type": "json_schema", "schema": self._schema()},
        )

    def artifacts(self, message: ResultMessage) -> dict[str, str]:
        """Check the terminal result before handing text to a downstream step."""
        if (
            message.is_error
            or message.subtype != "success"
            or message.terminal_reason not in (None, "completed")
        ):
            raise ValueError("Claude did not return a successful result")
        Draft202012Validator(self._schema()).validate(message.structured_output)
        return {key: message.structured_output[key] for key in self.outputs}


class ClaudeAgentAdapter:
    """PARSE adapter with an optional bridge for individual text steps."""

    name = "claude_agent"
    spec = "LOOPFILE-1.0"
    type = "execution"
    description = "Claude Agent SDK structured text artifacts"
    min_engine_version = "0.2.200"
    tools: ClassVar[list[str]] = []
    agent_roles: ClassVar[dict[str, str]] = {}
    trace_extensions: ClassVar[dict[str, dict[str, str]]] = {}
    delegates: ClassVar[dict[str, str]] = {}

    def parse(self, loopfile_yaml: str) -> Loopfile:
        return parse(loopfile_yaml)

    def request(self, loop: Loopfile, step_id: str) -> ArtifactRequest:
        """Compile one self-contained step, leaving execution to the caller."""
        steps = [s for s in loop.raw["STEPS"] if s["id"] == step_id]
        if len(steps) != 1:
            raise ValueError(f"Expected one step with id {step_id!r}")
        step = steps[0]
        agents = [a for a in loop.raw["AGENTS"] if a["name"] == step["uses"]]
        if len(agents) != 1:
            raise ValueError(f"Expected one agent named {step['uses']!r}")
        agent = agents[0]
        if "command" in step or loop.tools or agent.get("tools"):
            raise ValueError("Commands and tools are unsupported for text requests")
        if step.get("depends_on"):
            raise ValueError("A standalone request cannot resolve dependencies")
        if agent["model_tier"] not in {"haiku", "sonnet", "opus"}:
            raise ValueError(f"Unsupported Claude model tier: {agent['model_tier']}")
        outputs = tuple(step.get("produces", ()))
        if (
            not outputs
            or len(set(outputs)) != len(outputs)
            or not all(k.strip() for k in outputs)
        ):
            raise ValueError("Expected distinct, nonblank artifact names in produces")

        task = {
            "objective": loop.objective,
            "role": agent["role"],
            "instructions": agent.get("prompt", ""),
            "action": step["action"],
            "artifacts": outputs,
        }
        prompt = "Return each requested artifact as text.\n" + json.dumps(
            task, ensure_ascii=False
        )
        return ArtifactRequest(agent["model_tier"], prompt, outputs)


ADAPTER = ClaudeAgentAdapter
