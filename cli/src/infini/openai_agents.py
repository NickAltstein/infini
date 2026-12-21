"""Local OpenAI Agents SDK execution. Imported only for the optional adapter."""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import asdict
from pathlib import Path

from agents import Agent, Model, ModelResponse, RunConfig, Runner, Usage
from openai.types.responses import ResponseOutputMessage, ResponseOutputText

from . import engine
from .mock import MockResult, mock_execute
from .parse import Loopfile, Step, parse
from .trace import CheckResult, StepTrace, Trace, load_trace


class _LocalModel(Model):
    """Resolve a single structured SDK turn using a caller-owned step function."""

    def __init__(self, handler: Callable[..., MockResult]):
        self.handler = handler

    async def get_response(self, system_instructions, input, *args, **kwargs):
        # Runner normalizes a text prompt to a user message in some SDK versions.
        prompt = input if isinstance(input, str) else input[0]["content"]
        result = self.handler(**json.loads(prompt))
        # The SDK wraps a dataclass output type in a response field.
        encoded = json.dumps({"response": asdict(result)}, allow_nan=False)
        text = ResponseOutputText(type="output_text", text=encoded, annotations=[])
        message = ResponseOutputMessage(
            id="msg_step",
            type="message",
            role="assistant",
            status="completed",
            content=[text],
        )
        return ModelResponse(
            output=[message],
            usage=Usage(
                requests=1,
                input_tokens=result.tokens_in,
                output_tokens=result.tokens_out,
                total_tokens=result.tokens_in + result.tokens_out,
            ),
            response_id=None,
        )

    def stream_response(self, *args, **kwargs):
        raise NotImplementedError("INFINI collects complete step results")


class OpenAIAgentsAdapter:
    """Run one SDK agent turn per attempt, retaining INFINI's verifier and brakes."""

    name = "openai-agents"
    version = "0.1.0"
    parse = staticmethod(parse)

    def __init__(self, handler: Callable[..., MockResult] = mock_execute):
        self.model = _LocalModel(handler)

    def run(self, loopfile: Loopfile, *, mock: bool = True, **options) -> Trace:
        if not mock:
            raise ValueError("openai-agents supports local --mock execution only")
        return engine.run(loopfile, mock=True, stepper=self, **options)

    def execute(
        self, loopfile: Loopfile, step: Step, iteration: int, retry_attempt: int = 0
    ) -> MockResult:
        request = engine.step_arguments(loopfile, step, iteration, retry_attempt)
        agent = Agent(
            name=step.uses,
            instructions=f"Role: {request['agent_role']}. Objective: {loopfile.objective}",
            model=self.model,
            output_type=MockResult,
        )
        result = Runner.run_sync(
            agent,
            json.dumps(request),
            max_turns=1,
            run_config=RunConfig(
                tracing_disabled=True, trace_include_sensitive_data=False
            ),
        )
        return result.final_output_as(MockResult, raise_if_incorrect_type=True)

    @staticmethod
    def inspect(run_dir: str | Path, expected_pubkey_hex: str | None = None) -> Trace:
        """Read a typed trace. A pinned key requires a signed trace."""
        from .crypto import verify_trace_dict

        data = load_trace(Path(run_dir) / "run.json")
        signature = data["provenance"].get("engine_signature")
        if expected_pubkey_hex is not None or signature not in (
            None,
            "ed25519:placeholder",
        ):
            valid, reason = verify_trace_dict(
                data, expected_pubkey_hex=expected_pubkey_hex
            )
            if not valid:
                raise ValueError(reason)
        data["steps"] = [StepTrace(**step) for step in data["steps"]]
        data["verifications"] = [
            CheckResult(**check) for check in data["verifications"]
        ]
        return Trace(**data)
