"""Live step execution via the local Hermes Agent Chat Completions API."""

from __future__ import annotations

import http.client
import json
import os
import time
from graphlib import CycleError, TopologicalSorter
from pathlib import Path

from .parse import Loopfile, Step
from .trace import Trace, add_step, add_verification, finalize_trace, save_trace
from .verifier import SyntacticVerifier


def _artifact_stamp(root: Path, name: str) -> tuple[int, int, int] | None:
    """Only attribute files created or changed during this step to the gateway."""
    try:
        path = (root / name).resolve()
        if Path(name).is_absolute() or not path.is_relative_to(root.resolve()):
            raise HermesError("Artifact paths must be relative to --work-dir.")
        if not path.is_file():
            return None
        stat = path.stat()
        return stat.st_ino, stat.st_mtime_ns, stat.st_size
    except (OSError, ValueError, RuntimeError):
        raise HermesError("Cannot check the declared artifact.") from None


class HermesError(Exception):
    """Safe to include in a trace. Do not propagate headers or gateway error bodies."""


def _complete(prompt: dict, timeout: float) -> tuple[str, int, int]:
    key = os.getenv("INFINI_HERMES_KEY")
    if not key:
        raise HermesError(
            "Set INFINI_HERMES_KEY to the local gateway's API_SERVER_KEY."
        )
    try:
        port = int(os.getenv("INFINI_HERMES_PORT", "8642"))
        if not 1 <= port <= 65535:
            raise ValueError
    except ValueError:
        raise HermesError("Invalid INFINI_HERMES_PORT.") from None

    # The Loopfile cannot select a host, supply headers or follow redirects.
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
    body = json.dumps(
        {
            "model": "hermes-agent",
            "stream": False,
            "messages": [{"role": "user", "content": json.dumps(prompt)}],
        }
    )
    try:
        conn.request(
            "POST",
            "/v1/chat/completions",
            body,
            {
                "Authorization": f"Bearer {key}",
                "Content-Type": "application/json",
            },
        )
        response = conn.getresponse()
        if response.status != 200:
            raise HermesError(f"Hermes returned HTTP {response.status}.")
        raw = response.read(4 * 1024 * 1024 + 1)
        if len(raw) > 4 * 1024 * 1024:
            raise HermesError("Hermes reply exceeds 4 MiB.")
        data = json.loads(raw)
        choice = data["choices"][0]
        meta = data.get("hermes", {})
        if (
            response.getheader("X-Hermes-Completed") == "false"
            or response.getheader("X-Hermes-Partial") == "true"
            or meta.get("completed") is False
            or meta.get("partial")
            or meta.get("failed")
            or data.get("error")
            or choice["finish_reason"] != "stop"
        ):
            raise HermesError("Hermes did not complete the request.")
        text = choice["message"]["content"]
        if not isinstance(text, str) or not text.strip():
            raise HermesError("Empty reply from Hermes.")
        usage = data["usage"]
        sent, received = usage["prompt_tokens"], usage["completion_tokens"]
        if any(type(n) is not int or n < 0 for n in (sent, received)):
            raise HermesError("Invalid Hermes token usage.")
        return text.replace(key, "[redacted]"), sent, received
    except (OSError, http.client.HTTPException):
        raise HermesError(
            "Cannot reach the local Hermes gateway or request timed out."
        ) from None
    except (KeyError, IndexError, AttributeError, ValueError, TypeError):
        raise HermesError("Invalid Hermes chat completion.") from None
    finally:
        conn.close()


class _BudgetReached(Exception):
    pass


class _Run:
    def __init__(self, loop: Loopfile, trace: Trace, path: Path):
        self.loop = loop
        self.trace = trace
        self.path = path
        self.limits = trace.extensions["loop_brakes"]
        self.started = time.monotonic()
        self.micros = 0
        self.tokens = 0
        self.trace.extensions["hermes"]["cost_basis"] = (
            "estimate: $3/M input, $15/M output"
        )

    def check_budget(self) -> float:
        remaining = self.loop.budget.minutes * 60 - (time.monotonic() - self.started)
        limits = self.limits
        if remaining <= 0:
            brake = "max_minutes"
        elif self.micros / 1_000_000 >= limits["max_dollars"]:
            brake = "max_dollars"
        elif limits["max_tokens"] is not None and self.tokens >= limits["max_tokens"]:
            brake = "max_tokens"
        else:
            return remaining
        limits["tripped"] = {"brake": brake, "iteration": self.trace.iterations}
        raise _BudgetReached

    def call(self, prompt: dict, step: Step | None = None) -> str:
        timeout = self.check_budget()
        start = time.monotonic()
        try:
            text, sent, received = _complete(prompt, timeout=min(timeout, 120))
        except HermesError:
            if step is not None:
                add_step(
                    self.trace,
                    step.id,
                    step.name,
                    step.uses,
                    step.action,
                    [],
                    status="failed",
                )
            raise
        # Same estimate as the provider live engine. Use unrounded totals for brakes,
        # including judge calls, even if each request rounds to zero in a step trace.
        micros = sent * 3 + received * 15
        self.tokens += sent + received
        self.micros += micros
        if step is not None:
            add_step(
                self.trace,
                step.id,
                step.name,
                step.uses,
                step.action,
                [],
                micros / 1_000_000,
                (time.monotonic() - start) / 60,
                sent,
                received,
            )
            self.trace.steps[-1].extensions["hermes"] = {"response": text}
        self.trace.budget.update(
            spent_dollars=self.micros / 1_000_000,
            spent_minutes=round((time.monotonic() - self.started) / 60, 5),
            spent_tokens=self.tokens,
        )
        save_trace(self.trace, self.path)
        self.check_budget()
        return text

    def verify(self, answers: dict, work_dir: Path | None) -> bool:
        passed = True
        verifier = SyntacticVerifier(work_dir)
        for check in self.loop.verify.syntactic:
            if check in ("schema:valid", "steps:all_executed"):
                ok, detail = True, None
            elif check == "tools:available":
                ok, detail = False, "Gateway tool availability is not verified."
            elif work_dir is None:
                ok, detail = False, "Use --work-dir to verify actual files."
            else:
                ok, detail = verifier.check(check)
            add_verification(self.trace, check, ok, detail=detail)
            passed &= ok
        scores = []
        for check in self.loop.verify.semantic:
            reply = self.call(
                {
                    "instruction": 'Judge the answers against the check. Return only JSON {"passed": true or false, "confidence": 0 to 100}.',
                    "check": check,
                    "answers": answers,
                    "objective": self.loop.objective,
                }
            )
            try:
                result = json.loads(reply)
                score = result["confidence"]
                if (
                    type(result["passed"]) is not bool
                    or type(score) not in (int, float)
                    or not 0 <= score <= 100
                ):
                    raise ValueError
            except (KeyError, ValueError, TypeError):
                raise HermesError("Invalid Hermes verification response.") from None
            scores.append(score)
            add_verification(self.trace, check, result["passed"], confidence=score)
            passed &= result["passed"]
        if scores:
            mean = sum(scores) / len(scores)
            self.trace.extensions["hermes"]["mean_confidence"] = mean
            passed &= mean >= self.loop.verify.confidence_threshold
        return passed

    def execute(self, work_dir: Path | None) -> str:
        if self.loop.tools or any(agent.tools for agent in self.loop.agents):
            raise HermesError(
                "Hermes uses gateway tool policy. Loopfile tools are unsupported."
            )
        if self.loop.engine and any(
            self.loop.engine.get(k) for k in ("governance", "tools", "delegates")
        ):
            raise HermesError("Gateway policies cannot be configured by a Loopfile.")
        roles = {agent.name: agent.role for agent in self.loop.agents}
        steps = {step.id: step for step in self.loop.steps}
        if len(steps) != len(self.loop.steps):
            raise HermesError("Duplicate step ID.")
        if any(
            step.uses not in roles or not set(step.depends_on) <= steps.keys()
            for step in self.loop.steps
        ):
            raise HermesError("Unknown agent or step dependency.")
        try:
            order = list(
                TopologicalSorter(
                    {k: v.depends_on for k, v in steps.items()}
                ).static_order()
            )
        except CycleError:
            raise HermesError("Cyclic step dependencies are unsupported.") from None
        if any(s.produces for s in self.loop.steps) and work_dir is None:
            raise HermesError("Use --work-dir to check the declared Hermes artifacts.")
        previous = None
        for iteration in range(1, self.limits["max_runs"] + 1):
            self.trace.iterations = iteration
            answers = {}
            for key in order:
                step = steps[key]
                before = {p: _artifact_stamp(work_dir, p) for p in step.produces}
                answers[step.id] = self.call(
                    {
                        "instruction": "Perform the step and return its result.",
                        "objective": self.loop.objective,
                        "role": roles[step.uses],
                        "step": step.name,
                        "action": step.action,
                        "produces": step.produces,
                        "inputs": {key: answers[key] for key in step.depends_on},
                    },
                    step,
                )
                # The gateway owns tool execution. Never record a requested path
                # as a produced artifact solely on the strength of model output.
                if step.produces:
                    artifacts = [
                        p
                        for p in step.produces
                        if _artifact_stamp(work_dir, p) not in (None, before[p])
                    ]
                    self.trace.steps[-1].artifacts = artifacts
                    if len(artifacts) != len(step.produces):
                        self.trace.steps[-1].status = "failed"
                        raise HermesError(
                            "Missing or unchanged declared artifact in --work-dir."
                        )
                    save_trace(self.trace, self.path)
            passed = self.verify(answers, work_dir)
            self.check_budget()
            if passed:
                return "verified"
            stagnant = (
                self.limits["stagnant_consecutive_rounds"] + 1
                if previous == answers
                else 0
            )
            self.limits["stagnant_consecutive_rounds"] = stagnant
            if stagnant and stagnant >= self.limits["stagnation_limit"]:
                self.limits["tripped"] = {"brake": "stagnation", "iteration": iteration}
                return "stagnation_halted"
            previous = answers
        self.limits["tripped"] = {
            "brake": "max_runs",
            "iteration": self.trace.iterations,
        }
        return "unverified"


def run_live(
    loop: Loopfile, trace: Trace, output_dir: Path, working_dir: str | Path | None
) -> Trace:
    run = _Run(loop, trace, output_dir / "run.json")
    try:
        outcome = run.execute(Path(working_dir) if working_dir is not None else None)
    except _BudgetReached:
        outcome = "budget_exceeded"
    except HermesError as exc:
        trace.extensions["hermes"]["error"] = str(exc)
        outcome = "error"
    finalize_trace(trace, outcome)
    save_trace(trace, run.path)
    return trace
