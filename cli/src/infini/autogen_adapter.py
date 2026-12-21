"""Offline Loopfile dispatch using Microsoft AutoGen Core."""

import asyncio
from collections.abc import Callable
from contextlib import contextmanager
from dataclasses import dataclass
from graphlib import TopologicalSorter

from autogen_core import (
    AgentId,
    MessageContext,
    RoutedAgent,
    SingleThreadedAgentRuntime,
    message_handler,
)

from .mock import MockResult
from .parse import Loopfile, Step, parse


@dataclass(frozen=True)
class _Request:
    step_id: str
    iteration: int
    retry_attempt: int


class _Worker(RoutedAgent):
    def __init__(self, steps: dict[str, Step], execute: Callable):
        super().__init__("INFINI offline step worker")
        self.steps = steps
        self.execute = execute

    @message_handler
    async def handle(self, message: _Request, ctx: MessageContext) -> MockResult:
        return self.execute(
            self.steps[message.step_id],
            message.iteration,
            retry_attempt=message.retry_attempt,
        )


class AutoGenAdapter:
    """One runtime per loop, one worker per AGENTS name, including retries."""

    name = "autogen"
    parse = staticmethod(parse)

    def __init__(self, loopfile: Loopfile):
        self.workers = {
            agent.name: AgentId("infini", agent.name) for agent in loopfile.agents
        }
        if len(self.workers) != len(loopfile.agents):
            raise ValueError("AutoGen requires unique agent names")
        self.steps = {step.id: step for step in loopfile.steps}
        if len(self.steps) != len(loopfile.steps):
            raise ValueError("AutoGen requires unique step IDs")
        for step in loopfile.steps:
            if step.uses not in self.workers:
                raise ValueError(
                    f"Unknown AutoGen agent {step.uses!r} for step {step.id}"
                )
            for dep in step.depends_on:
                if dep not in self.steps:
                    raise ValueError(f"Unknown dependency {dep!r} for step {step.id}")
        graph = TopologicalSorter({s.id: s.depends_on for s in loopfile.steps})
        self.ordered_steps = [self.steps[key] for key in graph.static_order()]

    @contextmanager
    def session(self, execute: Callable):
        runtime = SingleThreadedAgentRuntime()

        async def start():
            await _Worker.register(
                runtime, "infini", lambda: _Worker(self.steps, execute)
            )
            runtime.start()

        def dispatch(step: Step, iteration: int, retry_attempt: int = 0) -> MockResult:
            request = _Request(step.id, iteration, retry_attempt)
            return runner.run(runtime.send_message(request, self.workers[step.uses]))

        with asyncio.Runner() as runner:
            runner.run(start())
            try:
                yield dispatch
            finally:
                runner.run(runtime.close())
